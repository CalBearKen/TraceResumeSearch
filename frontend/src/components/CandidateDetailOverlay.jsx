import React, { useEffect } from "react";
import { parseCandidate } from "../lib/format";

// Mirrors the template's ImageDetailOverlay: a dark blurred scrim, a two-column
// layout, serif title, a meta strip and a Close button + corner ×. The image
// slot is replaced with an embedded preview of the candidate's resume PDF.
export default function CandidateDetailOverlay({ candidate, rank, onClose }) {
  useEffect(() => {
    if (!candidate) return;
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [candidate, onClose]);

  const open = !!candidate;
  const { name, code } = candidate
    ? parseCandidate(candidate.candidate_id)
    : { name: "", code: "" };
  const rationale = candidate
    ? candidate.rationale || candidate.justification || ""
    : "";
  const docHref = candidate?.filename
    ? `/documents/${encodeURIComponent(candidate.filename)}`
    : null;

  return (
    <div
      onClick={onClose}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(10, 10, 10, 0.94)",
        backdropFilter: "blur(6px)",
        zIndex: 100,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "64px",
        opacity: open ? 1 : 0,
        pointerEvents: open ? "auto" : "none",
        transition: "opacity 0.35s ease",
      }}
    >
      {candidate && (
        <div
          onClick={(e) => e.stopPropagation()}
          style={{
            display: "grid",
            gridTemplateColumns: "minmax(0, 1.3fr) minmax(320px, 0.9fr)",
            gap: "56px",
            maxWidth: "1520px",
            width: "100%",
            maxHeight: "100%",
            alignItems: "stretch",
            transform: open ? "scale(1)" : "scale(0.98)",
            transition: "transform 0.35s ease",
          }}
        >
          {/* Document preview */}
          <div
            style={{
              position: "relative",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              height: "calc(100vh - 128px)",
              background: "#f4f4f4",
              boxShadow: "0 40px 100px rgba(0,0,0,0.5)",
            }}
          >
            {docHref ? (
              <iframe
                title={`${name} resume`}
                src={`${docHref}#view=FitH`}
                style={{ width: "100%", height: "100%", border: "none" }}
              />
            ) : (
              <span
                style={{
                  fontFamily: "system-ui, sans-serif",
                  fontSize: "13px",
                  letterSpacing: "0.04em",
                  textTransform: "uppercase",
                  color: "rgba(0,0,0,0.45)",
                }}
              >
                No document attached
              </span>
            )}
          </div>

          {/* Text panel */}
          <div
            style={{
              color: "#ffffff",
              fontFamily: "system-ui, -apple-system, sans-serif",
              display: "flex",
              flexDirection: "column",
              gap: "24px",
              maxHeight: "calc(100vh - 128px)",
              overflow: "auto",
            }}
          >
            <p
              style={{
                fontSize: "11px",
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                opacity: 0.55,
                margin: 0,
              }}
            >
              {`Candidate${rank ? ` — No. ${String(rank).padStart(2, "0")}` : ""} — Match Detail`}
            </p>

            <h2
              style={{
                fontFamily: "'Times New Roman', serif",
                fontSize: "clamp(28px, 2.6vw, 40px)",
                fontWeight: 400,
                lineHeight: 1.15,
                letterSpacing: "-0.01em",
                margin: 0,
              }}
            >
              {name}
            </h2>

            {rationale && (
              <p
                style={{
                  fontFamily: "'Times New Roman', serif",
                  fontSize: "18px",
                  lineHeight: 1.65,
                  color: "rgba(255,255,255,0.85)",
                  margin: 0,
                }}
              >
                {rationale}
              </p>
            )}

            <div
              style={{
                marginTop: "8px",
                paddingTop: "20px",
                borderTop: "1px solid rgba(255,255,255,0.15)",
                display: "grid",
                gridTemplateColumns: "110px 1fr",
                rowGap: "8px",
                fontSize: "13px",
                opacity: 0.75,
              }}
            >
              <span style={{ opacity: 0.6 }}>Candidate ID</span>
              <span style={{ fontFamily: "monospace" }}>
                {candidate.candidate_id}
              </span>
              {code && (
                <>
                  <span style={{ opacity: 0.6 }}>Reference</span>
                  <span>{code}</span>
                </>
              )}
              {candidate.filename && (
                <>
                  <span style={{ opacity: 0.6 }}>File</span>
                  <span style={{ fontFamily: "monospace" }}>
                    {candidate.filename}
                  </span>
                </>
              )}
            </div>

            <div style={{ display: "flex", gap: "12px", marginTop: "16px" }}>
              {docHref && (
                <a
                  href={docHref}
                  target="_blank"
                  rel="noreferrer"
                  style={{
                    background: "#fff",
                    color: "#000",
                    textDecoration: "none",
                    padding: "10px 22px",
                    fontFamily: "system-ui, sans-serif",
                    fontSize: "13px",
                    letterSpacing: "0.04em",
                  }}
                >
                  Open Document
                </a>
              )}
              <button
                onClick={onClose}
                style={{
                  background: "transparent",
                  color: "#fff",
                  border: "1px solid rgba(255,255,255,0.35)",
                  padding: "10px 22px",
                  fontFamily: "system-ui, sans-serif",
                  fontSize: "13px",
                  letterSpacing: "0.04em",
                  cursor: "pointer",
                  transition: "background 0.2s ease, border-color 0.2s ease",
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.background = "rgba(255,255,255,0.08)";
                  e.currentTarget.style.borderColor = "rgba(255,255,255,0.6)";
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.background = "transparent";
                  e.currentTarget.style.borderColor = "rgba(255,255,255,0.35)";
                }}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Close X (corner) */}
      <button
        onClick={onClose}
        aria-label="Close"
        style={{
          position: "fixed",
          top: "24px",
          right: "32px",
          background: "transparent",
          border: "none",
          color: "#fff",
          fontSize: "28px",
          lineHeight: 1,
          cursor: "pointer",
          padding: "8px 12px",
          opacity: 0.7,
          transition: "opacity 0.2s ease",
        }}
        onMouseEnter={(e) => (e.currentTarget.style.opacity = "1")}
        onMouseLeave={(e) => (e.currentTarget.style.opacity = "0.7")}
      >
        ×
      </button>
    </div>
  );
}
