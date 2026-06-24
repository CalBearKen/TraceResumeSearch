import React from "react";

// Mirrors the template's /info page: a two-column layout with a bio on the left
// and a contact / facts list on the right, vertically centered.
const PARAGRAPHS = [
  "TRACE is an autonomous recruiter that reads your entire resume library and finds the people who actually match what you're looking for — not just the ones who happened to use the right keywords. Describe the role in plain language and the agent does the rest.",
  "Under the hood, every resume is parsed and embedded into a binary semantic index. When you search, an agent decomposes your request into distinct queries, runs them across the index, then cross-references the results to rank candidates who match on multiple dimensions.",
  "Drop in a folder of PDFs or a ZIP archive to build your index, then search by intent. Click any candidate to read the agent's reasoning alongside the original document.",
];

const FACTS = [
  { label: "Search", value: "Natural-language, semantic" },
  { label: "Formats", value: "PDF · DOCX · TXT · ZIP" },
  { label: "Engine", value: "TRACE binary vector index" },
  { label: "Capacity", value: "Up to 10,000 files per batch" },
];

export default function InfoView() {
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "minmax(0, 1.35fr) minmax(0, 1fr)",
        gap: "64px",
        maxWidth: "1280px",
        margin: "0 auto",
        padding: "160px 48px 100px",
        boxSizing: "border-box",
        alignItems: "start",
        fontFamily: "var(--sans)",
      }}
    >
      {/* LEFT — about */}
      <div>
        <p className="eyebrow" style={{ margin: "0 0 28px 0" }}>
          About — Autonomous Resume Intelligence
        </p>
        <h1
          className="serif"
          style={{
            fontSize: "clamp(32px, 3.6vw, 52px)",
            fontWeight: 400,
            lineHeight: 1.08,
            letterSpacing: "-0.01em",
            margin: "0 0 40px 0",
          }}
        >
          Find the right candidate by intent, not keywords.
        </h1>
        <div
          className="serif"
          style={{ fontSize: "17px", lineHeight: 1.65, color: "#111" }}
        >
          {PARAGRAPHS.map((p, i) => (
            <p key={i} style={{ margin: "0 0 18px 0" }}>
              {p}
            </p>
          ))}
        </div>
      </div>

      {/* RIGHT — facts */}
      <div style={{ alignSelf: "center" }}>
        <p className="eyebrow" style={{ margin: "0 0 24px 0" }}>
          At a glance
        </p>
        <dl
          style={{
            display: "grid",
            gridTemplateColumns: "130px 1fr",
            rowGap: "14px",
            columnGap: "20px",
            fontSize: "15px",
            margin: 0,
          }}
        >
          {FACTS.map((f, i) => (
            <React.Fragment key={i}>
              <dt style={{ opacity: 0.5 }}>{f.label}</dt>
              <dd style={{ margin: 0, lineHeight: 1.4 }}>{f.value}</dd>
            </React.Fragment>
          ))}
        </dl>
        <div
          style={{
            marginTop: "48px",
            paddingTop: "24px",
            borderTop: "1px solid rgba(0,0,0,0.12)",
            fontSize: "12px",
            color: "#000",
            opacity: 0.4,
            letterSpacing: "0.02em",
          }}
        >
          © 2026 TRACE
        </div>
      </div>
    </div>
  );
}
