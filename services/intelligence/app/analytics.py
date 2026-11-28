from pydantic import BaseModel
from psycopg import AsyncConnection


class StageConversionMetric(BaseModel):
    stage_id: str
    stage_name: str
    stage_order: int
    opportunity_count: int
    total_amount: float
    weighted_amount: float


class SalesIntelligenceReport(BaseModel):
    organization_id: str
    lookback_days: int
    open_opportunities: int
    average_deal_size: float
    win_rate: float
    avg_sales_cycle_days: float
    daily_sales_velocity: float
    weighted_forecast_total: float
    commit_forecast_total: float
    stage_breakdown: list[StageConversionMetric]
    assumptions: list[str]


async def compute_sales_intelligence(conn: AsyncConnection, organization_id: str, lookback_days: int = 90) -> SalesIntelligenceReport:
    cur = await conn.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE ps.is_closed_won),
            COUNT(*) FILTER (WHERE ps.is_closed_lost),
            COALESCE(AVG(o.amount) FILTER (WHERE ps.is_closed_won), 0),
            COALESCE(AVG(EXTRACT(EPOCH FROM (o.closed_at - o.created_at)) / 86400.0) FILTER (WHERE ps.is_closed_won AND o.closed_at IS NOT NULL), 1.0)
        FROM opportunities o
        JOIN pipeline_stages ps ON ps.id = o.stage_id
        WHERE o.organization_id = %s AND o.deleted_at IS NULL
        """,
        (organization_id,),
    )
    won, lost, avg_won, avg_cycle = await cur.fetchone()
    closed_total = (won or 0) + (lost or 0)
    win_rate = round(won / closed_total, 4) if closed_total > 0 else 0.0
    cycle_days = max(1.0, round(float(avg_cycle or 1.0), 2))
    acv = round(float(avg_won or 0.0), 2)

    cur = await conn.execute(
        """
        SELECT ps.id::text, ps.name, ps.stage_order, COUNT(o.id),
               COALESCE(SUM(o.amount), 0),
               COALESCE(SUM(o.amount * (ps.win_probability / 100.0)), 0),
               COALESCE(SUM(o.amount) FILTER (WHERE o.forecast_category = 'commit'), 0)
        FROM pipeline_stages ps
        JOIN pipelines p ON p.id = ps.pipeline_id
        LEFT JOIN opportunities o ON o.stage_id = ps.id AND o.organization_id = %s AND o.deleted_at IS NULL AND o.forecast_category <> 'omitted'
        WHERE p.organization_id = %s AND ps.is_closed_won = FALSE AND ps.is_closed_lost = FALSE
        GROUP BY ps.id, ps.name, ps.stage_order
        ORDER BY ps.stage_order ASC
        """,
        (organization_id, organization_id),
    )
    stages, open_opps, weighted_total, commit_total = [], 0, 0.0, 0.0
    for sid, sname, sorder, cnt, total_amt, weighted_amt, commit_amt in await cur.fetchall():
        open_opps += int(cnt)
        weighted_total += float(weighted_amt)
        commit_total += float(commit_amt)
        stages.append(StageConversionMetric(stage_id=sid, stage_name=sname, stage_order=int(sorder), opportunity_count=int(cnt), total_amount=round(float(total_amt), 2), weighted_amount=round(float(weighted_amt), 2)))

    daily_velocity = round((open_opps * acv * win_rate) / cycle_days, 2)
    return SalesIntelligenceReport(
        organization_id=organization_id, lookback_days=lookback_days, open_opportunities=open_opps,
        average_deal_size=acv, win_rate=win_rate, avg_sales_cycle_days=cycle_days,
        daily_sales_velocity=daily_velocity, weighted_forecast_total=round(weighted_total, 2),
        commit_forecast_total=round(commit_total, 2), stage_breakdown=stages,
        assumptions=[
            "Sales Velocity = (Open Opportunities * Avg Closed-Won ACV * Win Rate) / Avg Sales Cycle Days.",
            "Opportunities with forecast_category='omitted' are excluded from weighted and commit forecasts.",
            "Average sales cycle is floored at 1.0 day to prevent division-by-zero on same-day closes.",
        ],
    )
