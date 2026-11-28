import express from 'express';
import cors from 'cors';
import { Pool } from 'pg';
import { randomUUID } from 'node:crypto';

const app = express();
app.use(cors({ origin: true, credentials: true }));
app.use(express.json());

const pool = new Pool({ connectionString: process.env.DATABASE_URL });
const DEFAULT_ORG = '11111111-1111-1111-1111-111111111111';
const DEFAULT_USER = '33333333-3333-3333-3333-333333333331';
const INTELLIGENCE_URL = process.env.INTELLIGENCE_URL || 'http://intelligence:8000';
const SERVICE_KEY = process.env.INTERNAL_SERVICE_KEY || 'dev_internal_key';

app.get('/health/ready', async (_req, res) => {
  try {
    await pool.query('SELECT 1');
    res.json({ status: 'ready' });
  } catch {
    res.status(503).json({ status: 'unhealthy' });
  }
});

app.get('/api/v1/pipelines/default/board', async (_req, res) => {
  const pipeRes = await pool.query('SELECT id, name FROM pipelines WHERE organization_id = $1 AND is_default = TRUE LIMIT 1', [DEFAULT_ORG]);
  const pipeline = pipeRes.rows[0];
  const stagesRes = await pool.query('SELECT id, name, stage_order, win_probability FROM pipeline_stages WHERE pipeline_id = $1 ORDER BY stage_order ASC', [pipeline.id]);
  const oppsRes = await pool.query(
    `SELECT o.id, o.title, o.stage_id, o.amount::float, o.version, o.forecast_category, c.name AS company_name
     FROM opportunities o
     JOIN companies c ON c.id = o.company_id
     WHERE o.organization_id = $1 AND o.deleted_at IS NULL
     ORDER BY o.created_at DESC`,
    [DEFAULT_ORG]
  );
  res.json({ pipelineId: pipeline.id, pipelineName: pipeline.name, stages: stagesRes.rows, opportunities: oppsRes.rows });
});

app.patch('/api/v1/opportunities/:id/stage', async (req, res) => {
  const { targetStageId, expectedVersion } = req.body;
  const requestId = randomUUID();
  const updated = await pool.query(
    `UPDATE opportunities
     SET stage_id = $1, version = version + 1, updated_at = now()
     WHERE id = $2 AND organization_id = $3 AND version = $4
     RETURNING id, title, stage_id, amount::float, version`,
    [targetStageId, req.params.id, DEFAULT_ORG, expectedVersion]
  );
  if (updated.rowCount === 0) {
    return res.status(409).json({
      error: { code: 'CONCURRENT_MODIFICATION', message: 'Opportunity was modified by another user.', requestId },
    });
  }
  await pool.query(
    `INSERT INTO audit_logs (organization_id, actor_id, action, entity_type, entity_id, after_state, request_id)
     VALUES ($1, $2, 'stage_change', 'opportunity', $3, $4, $5)`,
    [DEFAULT_ORG, DEFAULT_USER, req.params.id, JSON.stringify(updated.rows[0]), requestId]
  );
  res.json(updated.rows[0]);
});

app.get('/api/v1/analytics/sales-intelligence', async (_req, res) => {
  const resp = await fetch(`${INTELLIGENCE_URL}/v1/analytics/sales-intelligence?organization_id=${DEFAULT_ORG}`, {
    headers: { 'X-Service-Key': SERVICE_KEY },
  });
  const data = await resp.json();
  res.status(resp.status).json(data);
});

app.get('/api/v1/leads', async (_req, res) => {
  const leadsRes = await pool.query(
    `SELECT id, first_name, last_name, email, phone_e164, company_name, source, status, score
     FROM leads WHERE organization_id = $1 AND deleted_at IS NULL ORDER BY score DESC`,
    [DEFAULT_ORG]
  );
  res.json({ leads: leadsRes.rows });
});

const port = Number(process.env.PORT || 4000);
app.listen(port, () => console.log(`ClientSphere API listening on port ${port}`));
