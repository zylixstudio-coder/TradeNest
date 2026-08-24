import { BookOpen, ChevronDown } from "lucide-react";

import { ENTRY_STACK, REGIME_LOGIC } from "../content/signalLogic";

type LogicBlock = (typeof REGIME_LOGIC)[number];

function LogicAccordion({ block }: { block: LogicBlock }) {
  return (
    <details className="logic-accordion" style={{ borderTopColor: block.color }}>
      <summary className="logic-accordion-summary">
        <span className="logic-accordion-mark" aria-hidden="true" style={{ background: block.color }} />
        <div className="logic-accordion-copy">
          <h4 style={{ color: block.color }}>{block.title}</h4>
          <p>{block.summary}</p>
        </div>
        <span className="logic-accordion-actions">
          <span className="logic-accordion-state logic-accordion-state--closed">Open</span>
          <span className="logic-accordion-state logic-accordion-state--open">Hide</span>
          <ChevronDown size={18} className="logic-chevron" />
        </span>
      </summary>
      <div className="logic-accordion-body">
        <ul className="logic-accordion-list">
          {block.bullets.map((b) => (
            <li key={b}>{b}</li>
          ))}
        </ul>
        {block.formula ? <p className="logic-formula">{block.formula}</p> : null}
      </div>
    </details>
  );
}

export function SignalLogicGuide() {
  return (
    <section className="panel logic-guide-panel">
      <div className="logic-guide-header">
        <BookOpen size={22} className="logic-guide-icon" />
        <div>
          <h3>How signals are calculated</h3>
          <p className="subtext">
            Tap any bar to expand it. Everything starts collapsed, so the guide stays compact until you need the
            details. Use <strong>Signal checklist</strong> for live gate-by-gate status.
          </p>
        </div>
      </div>

      <div className="logic-group">
        <div className="logic-group-head">
          <div>
            <p className="logic-group-kicker">Regime layer</p>
            <h4>Dashboard classification rules</h4>
          </div>
          <span className="logic-group-pill">4 bars</span>
        </div>
        <div className="logic-accordion-stack">
          {REGIME_LOGIC.map((block) => (
            <LogicAccordion key={block.id} block={block} />
          ))}
        </div>
      </div>

      <div className="logic-group">
        <div className="logic-group-head">
          <div>
            <p className="logic-group-kicker">Entry stack</p>
            <h4>Live gates and risk sizing</h4>
          </div>
          <span className="logic-group-pill">2 bars</span>
        </div>
        <div className="logic-accordion-stack">
          {ENTRY_STACK.map((block) => (
            <LogicAccordion key={block.id} block={block} />
          ))}
        </div>
      </div>

    </section>
  );
}
