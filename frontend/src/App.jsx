import React, { useState } from "react";
import { Mic, Settings } from "lucide-react";
import AgentTimeline from "./components/AgentTimeline";
import BatchIngestZone from "./components/BatchIngestZone";
import CandidateDetailOverlay from "./components/CandidateDetailOverlay";
import InfoView from "./components/InfoView";
import SettingsPanel from "./components/SettingsPanel";

function App() {
  const [query, setQuery] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [searchTrigger, setSearchTrigger] = useState(0);
  const [view, setView] = useState("home"); // 'home' | 'about'
  const [selected, setSelected] = useState(null); // { candidate, rank }
  const [showSettings, setShowSettings] = useState(false);

  const handleVoiceInput = () => {
    if (
      !("webkitSpeechRecognition" in window) &&
      !("SpeechRecognition" in window)
    ) {
      alert("Speech recognition not supported in this browser.");
      return;
    }

    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    const recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.lang = "en-US";

    recognition.onstart = () => setIsRecording(true);

    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      setQuery(transcript);
      setSearchTrigger((prev) => prev + 1); // Auto-trigger search
    };

    recognition.onerror = (event) => {
      console.error(event.error);
      setIsRecording(false);
    };

    recognition.onend = () => setIsRecording(false);

    recognition.start();
  };

  const handleSearch = () => {
    if (query.trim() !== "") {
      setSearchTrigger((prev) => prev + 1);
    }
  };

  const hasSearched = searchTrigger > 0;

  return (
    <div style={{ position: "relative", minHeight: "100vh" }}>
      {/* Top bar — brand + nav (mirrors the template corners) */}
      <button
        className="brand"
        onClick={() => setView("home")}
        style={{ position: "fixed", top: 24, left: 32, zIndex: 20 }}
      >
        TRACE
      </button>
      <div style={{ position: "fixed", top: 24, right: 32, zIndex: 20, display: "flex", gap: "24px", alignItems: "center" }}>
        {view === "home" && (
          <button
            className="nav-link"
            onClick={() => setShowSettings(true)}
            style={{ display: "flex", alignItems: "center", justifyContent: "center" }}
            aria-label="Settings"
          >
            <Settings size={18} strokeWidth={1.6} />
          </button>
        )}
        <button
          className="nav-link"
          onClick={() => setView(view === "home" ? "about" : "home")}
        >
          {view === "home" ? "About" : "Back"}
        </button>
      </div>

      {view === "about" ? (
        <InfoView />
      ) : (
        <main
          style={{
            maxWidth: "920px",
            margin: "0 auto",
            padding: hasSearched ? "150px 32px 120px" : "0 32px",
            minHeight: hasSearched ? "auto" : "100vh",
            display: "flex",
            flexDirection: "column",
            justifyContent: hasSearched ? "flex-start" : "center",
            transition: "padding 0.4s ease",
          }}
        >
          {/* Hero */}
          <div style={{ textAlign: hasSearched ? "left" : "center" }}>
            {!hasSearched && (
              <p className="eyebrow" style={{ marginBottom: 24 }}>
                Autonomous Resume Intelligence
              </p>
            )}
            <h1
              className="serif"
              style={{
                fontSize: hasSearched
                  ? "clamp(26px, 3vw, 38px)"
                  : "clamp(34px, 5vw, 64px)",
                fontWeight: 400,
                lineHeight: 1.08,
                letterSpacing: "-0.015em",
                margin: 0,
                transition: "font-size 0.4s ease",
              }}
            >
              {hasSearched
                ? "Search results"
                : "Find the right candidate in seconds."}
            </h1>
            {!hasSearched && (
              <p
                className="serif"
                style={{
                  fontSize: "clamp(16px, 1.5vw, 19px)",
                  lineHeight: 1.5,
                  color: "var(--muted)",
                  margin: "20px auto 0",
                  maxWidth: "54ch",
                }}
              >
                Describe the role in plain language. An autonomous agent searches
                your indexed resumes and ranks the people who match.
              </p>
            )}
          </div>

          {/* Search bar */}
          <div
            style={{
              display: "flex",
              gap: "10px",
              marginTop: hasSearched ? 36 : 44,
            }}
          >
            <input
              type="text"
              className="search-field"
              placeholder="e.g. Senior Python engineer with ML and team leadership"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            />
            <button
              className="btn-ghost"
              onClick={handleVoiceInput}
              aria-label="Voice input"
              style={{
                width: 56,
                flexShrink: 0,
                background: isRecording ? "rgba(0,0,0,0.06)" : "transparent",
              }}
            >
              <Mic size={18} strokeWidth={1.6} />
            </button>
            <button
              className="btn-solid"
              onClick={handleSearch}
              disabled={query.trim() === ""}
            >
              Execute
            </button>
          </div>

          {/* Results / agent log */}
          {hasSearched && (
            <div style={{ marginTop: 64 }}>
              <AgentTimeline
                query={query}
                trigger={searchTrigger}
                onSelectCandidate={(candidate, rank) =>
                  setSelected({ candidate, rank })
                }
              />
            </div>
          )}

          {/* Ingest zone */}
          <div
            style={{
              marginTop: hasSearched ? 80 : 56,
              maxWidth: hasSearched ? "100%" : "560px",
              width: "100%",
              marginLeft: hasSearched ? 0 : "auto",
              marginRight: hasSearched ? 0 : "auto",
            }}
          >
            <BatchIngestZone />
          </div>
        </main>
      )}

      {/* Footer */}
      <div
        style={{
          position: "fixed",
          bottom: 20,
          left: "50%",
          transform: "translateX(-50%)",
          fontFamily: "var(--sans)",
          fontSize: 12,
          opacity: 0.5,
          letterSpacing: "0.02em",
          pointerEvents: "none",
        }}
      >
        © 2026 TRACE
      </div>

      <SettingsPanel
        isOpen={showSettings}
        onClose={() => setShowSettings(false)}
      />

      <CandidateDetailOverlay
        candidate={selected?.candidate || null}
        rank={selected?.rank}
        onClose={() => setSelected(null)}
      />
    </div>
  );
}

export default App;
