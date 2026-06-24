import React, { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { parseCandidate } from "../lib/format";

const LABELS = {
  status: "Status",
  thought: "Reasoning",
  tool_call: "Search",
  tool_result: "Result",
  error: "Error",
};

// The agent's final reasoning turn echoes the raw ```json``` candidate block —
// those candidates are already rendered as cards below, so strip fenced blocks
// (and any trailing bare JSON array) to keep the reasoning log clean.
const cleanThought = (text) =>
  String(text)
    .replace(/```[\s\S]*?```/g, "")
    .replace(/\[\s*\{[\s\S]*\}\s*\]\s*$/g, "")
    .trim();

const AgentTimeline = ({ query, trigger, onSelectCandidate }) => {
  const [events, setEvents] = useState([]);
  const [candidates, setCandidates] = useState([]);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (trigger === 0 || !query) return;

    setEvents([]);
    setCandidates([]);
    setRunning(true);

    const eventSource = new EventSource(
      `/api/search/stream?query=${encodeURIComponent(query)}`
    );

    eventSource.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data);
        if (data.event === "complete") {
          if (data.candidates) setCandidates(data.candidates);
          setRunning(false);
          eventSource.close();
        } else if (data.event === "error") {
          setEvents((prev) => [...prev, { type: "error", text: data.data }]);
          setRunning(false);
          eventSource.close();
        } else {
          const text =
            data.event === "thought" ? cleanThought(data.data) : data.data;
          if (text) {
            setEvents((prev) => [...prev, { type: data.event, text }]);
          }
        }
      } catch (err) {
        console.error(err);
      }
    };

    eventSource.onerror = () => {
      setRunning(false);
      eventSource.close();
    };

    return () => eventSource.close();
  }, [trigger]);

  const hasActivity = events.length > 0 || running;

  return (
    <div>
      {/* Agent reasoning log */}
      {hasActivity && (
        <div style={{ marginBottom: candidates.length > 0 ? "72px" : 0 }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "12px",
              marginBottom: "20px",
            }}
          >
            <span className="eyebrow">Agent Log</span>
            {running && <span className="live-dot" />}
          </div>

          <div style={{ maxHeight: "320px", overflowY: "auto" }}>
            {events.length === 0 && running && (
              <div style={{ color: "var(--muted)", fontSize: "15px" }}>
                Establishing uplink…
              </div>
            )}
            {events.map((ev, i) => (
              <div
                key={i}
                className="fade-in"
                style={{
                  display: "grid",
                  gridTemplateColumns: "92px 1fr",
                  gap: "20px",
                  padding: "12px 0",
                  borderTop: i === 0 ? "none" : "1px solid var(--line)",
                  alignItems: "baseline",
                }}
              >
                <span
                  className="eyebrow"
                  style={{
                    opacity: ev.type === "error" ? 0.9 : 0.45,
                  }}
                >
                  {LABELS[ev.type] || ev.type}
                </span>
                <span
                  style={{
                    fontFamily:
                      ev.type === "thought" ? "var(--serif)" : "var(--sans)",
                    fontSize: ev.type === "thought" ? "16px" : "14px",
                    lineHeight: 1.55,
                    color:
                      ev.type === "error"
                        ? "#b00020"
                        : ev.type === "thought"
                        ? "var(--ink)"
                        : "rgba(0,0,0,0.7)",
                    whiteSpace: "pre-wrap",
                  }}
                >
                  {ev.text}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Candidate results */}
      {candidates.length > 0 && (
        <div className="fade-in">
          <div style={{ marginBottom: "8px" }}>
            <span className="eyebrow">
              Identified Candidates — {candidates.length}
            </span>
          </div>

          <div>
            {candidates.map((c, i) => {
              const { name } = parseCandidate(c.candidate_id);
              const rationale = c.rationale || c.justification || "";
              return (
                <div
                  key={i}
                  className="result-row"
                  onClick={() => onSelectCandidate(c, i + 1)}
                >
                  <span
                    className="serif"
                    style={{ fontSize: "20px", opacity: 0.35 }}
                  >
                    {String(i + 1).padStart(2, "0")}
                  </span>

                  <div>
                    <h3
                      className="serif"
                      style={{
                        fontSize: "clamp(20px, 2vw, 26px)",
                        fontWeight: 400,
                        lineHeight: 1.2,
                        margin: "0 0 8px 0",
                      }}
                    >
                      {name}
                    </h3>
                    {rationale && (
                      <p
                        style={{
                          fontSize: "14px",
                          lineHeight: 1.55,
                          color: "var(--muted)",
                          margin: 0,
                          maxWidth: "62ch",
                        }}
                      >
                        {rationale}
                      </p>
                    )}
                  </div>

                  <span
                    className="result-action eyebrow"
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "6px",
                      opacity: 0.55,
                      whiteSpace: "nowrap",
                    }}
                  >
                    View <ArrowUpRight size={14} />
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};

export default AgentTimeline;
