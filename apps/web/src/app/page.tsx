'use client';

import { useEffect, useState } from 'react';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:4000/api/v1';

interface Stage { id: string; name: string; win_probability: number; }
interface Opp { id: string; title: string; company_name: string; stage_id: string; amount: number; version: number; forecast_category: string; }
interface Lead { id: string; first_name: string; last_name: string; email: string; company_name: string; source: string; status: string; score: number; }
interface Intel { open_opportunities: number; average_deal_size: number; win_rate: number; daily_sales_velocity: number; weighted_forecast_total: number; commit_forecast_total: number; assumptions: string[]; }

export default function HomePage() {
  const [tab, setTab] = useState<'pipeline' | 'leads' | 'analytics'>('pipeline');
  const [stages, setStages] = useState<Stage[]>([]);
  const [opps, setOpps] = useState<Opp[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [intel, setIntel] = useState<Intel | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadAll() {
    const [boardRes, leadsRes, intelRes] = await Promise.all([
      fetch(`${API_BASE}/pipelines/default/board`).then((r) => r.json()),
      fetch(`${API_BASE}/leads`).then((r) => r.json()),
      fetch(`${API_BASE}/analytics/sales-intelligence`).then((r) => r.json()),
    ]);
    setStages(boardRes.stages || []);
    setOpps(boardRes.opportunities || []);
    setLeads(leadsRes.leads || []);
    setIntel(intelRes);
  }

  useEffect(() => { void loadAll(); }, []);

  async function moveStage(opp: Opp, targetStageId: string) {
    setNotice(null);
    const res = await fetch(`${API_BASE}/opportunities/${opp.id}/stage`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ targetStageId, expectedVersion: opp.version }),
    });
    if (res.status === 409) {
      setNotice('409 Conflict: Opportunity was updated by another rep. Reloading latest state.');
    }
    await loadAll();
  }

  return (
    <div>
      <nav className="nav">
        <div className="brand">ClientSphere CRM</div>
        <div className="tabs">
          <button className={`tab ${tab === 'pipeline' ? 'active' : ''}`} onClick={() => setTab('pipeline')}>Pipeline Kanban</button>
          <button className={`tab ${tab === 'leads' ? 'active' : ''}`} onClick={() => setTab('leads')}>Scored Leads</button>
          <button className={`tab ${tab === 'analytics' ? 'active' : ''}`} onClick={() => setTab('analytics')}>Sales Intelligence</button>
        </div>
      </nav>

      <main className="container">
        {notice && <div className="card" style={{ marginBottom: 16, borderColor: '#f59e0b', background: '#fffbeb' }}>{notice}</div>}

        {intel && (
          <div className="kpi-grid">
            <div className="card"><div className="kpi-label">Weighted Forecast</div><div className="kpi-val">${intel.weighted_forecast_total.toLocaleString()}</div></div>
            <div className="card"><div className="kpi-label">Commit Forecast</div><div className="kpi-val">${intel.commit_forecast_total.toLocaleString()}</div></div>
            <div className="card"><div className="kpi-label">Daily Sales Velocity</div><div className="kpi-val">${intel.daily_sales_velocity.toLocaleString()}/d</div></div>
            <div className="card"><div className="kpi-label">Win Rate</div><div className="kpi-val">{(intel.win_rate * 100).toFixed(1)}%</div></div>
          </div>
        )}

        {tab === 'pipeline' && (
          <div className="kanban">
            {stages.map((stage) => {
              const cards = opps.filter((o) => o.stage_id === stage.id);
              const total = cards.reduce((s, c) => s + c.amount, 0);
              return (
                <div key={stage.id} className="col">
                  <div className="col-head">
                    <span>{stage.name} ({stage.win_probability}%)</span>
                    <span>${total.toLocaleString()}</span>
                  </div>
                  {cards.map((opp) => (
                    <div key={opp.id} className="deal">
                      <div className="deal-title">{opp.title}</div>
                      <div className="deal-co">{opp.company_name}</div>
                      <div className="deal-meta">
                        <span>${opp.amount.toLocaleString()}</span>
                        <span>v{opp.version}</span>
                      </div>
                      <select value={opp.stage_id} onChange={(e) => moveStage(opp, e.target.value)}>
                        {stages.map((s) => (
                          <option key={s.id} value={s.id}>Move to: {s.name}</option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
        )}

        {tab === 'leads' && (
          <div className="card">
            <table>
              <thead>
                <tr><th>Name</th><th>Company</th><th>Email</th><th>Source</th><th>Score</th><th>Status</th></tr>
              </thead>
              <tbody>
                {leads.map((l) => (
                  <tr key={l.id}>
                    <td><strong>{l.first_name} {l.last_name}</strong></td>
                    <td>{l.company_name}</td>
                    <td>{l.email}</td>
                    <td>{l.source}</td>
                    <td><span className="badge">{l.score} / 100</span></td>
                    <td>{l.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'analytics' && intel && (
          <div className="card">
            <h3 style={{ marginBottom: 12 }}>FastAPI Sales Intelligence Assumptions</h3>
            {intel.assumptions.map((a, i) => (
              <p key={i} style={{ fontSize: 13, color: '#475569', marginBottom: 6 }}>• {a}</p>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
