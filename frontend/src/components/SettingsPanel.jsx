import React, { useState, useEffect } from "react";

export default function SettingsPanel({ isOpen, onClose }) {
  const [backend, setBackend] = useState("gemini");
  const [vllmUrl, setVllmUrl] = useState("");
  const [vllmModel, setVllmModel] = useState("");
  const [testStatus, setTestStatus] = useState(null); // null | 'testing' | 'success' | 'warning' | 'error'
  const [testMessage, setTestMessage] = useState("");
  const [saveStatus, setSaveStatus] = useState(null); // null | 'saving' | 'success' | 'error'

  useEffect(() => {
    if (isOpen) {
      fetch("/api/settings")
        .then((res) => res.json())
        .then((data) => {
          setBackend(data.backend);
          setVllmUrl(data.vllm_url || "");
          setVllmModel(data.vllm_model || "");
          setTestStatus(null);
          setTestMessage("");
          setSaveStatus(null);
        })
        .catch((err) => console.error("Error loading settings:", err));
    }
  }, [isOpen]);

  const handleTestConnection = async () => {
    setTestStatus("testing");
    setTestMessage("Pinging vLLM model list...");
    try {
      const res = await fetch("/api/settings/test-vllm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ vllm_url: vllmUrl, vllm_model: vllmModel })
      });
      const data = await res.json();
      setTestStatus(data.status);
      setTestMessage(data.message || "");
    } catch (err) {
      setTestStatus("error");
      setTestMessage("Failed to connect to the backend server.");
    }
  };

  const handleSave = async () => {
    setSaveStatus("saving");
    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          backend,
          vllm_url: vllmUrl,
          vllm_model: vllmModel
        })
      });
      if (res.ok) {
        setSaveStatus("success");
        setTimeout(() => {
          onClose();
        }, 800);
      } else {
        setSaveStatus("error");
      }
    } catch (err) {
      setSaveStatus("error");
    }
  };

  const selectPreset = (modelName) => {
    setVllmModel(modelName);
  };

  if (!isOpen) return null;

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(0, 0, 0, 0.45)",
        backdropFilter: "blur(4px)",
        zIndex: 90,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "24px",
      }}
      onClick={onClose}
    >
      <div
        style={{
          background: "var(--paper)",
          border: "1px solid var(--line-strong)",
          width: "100%",
          maxWidth: "520px",
          padding: "36px",
          display: "flex",
          flexDirection: "column",
          gap: "28px",
          boxShadow: "0 24px 64px rgba(0,0,0,0.18)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div>
          <p className="eyebrow" style={{ marginBottom: "8px" }}>Configuration</p>
          <h2 className="serif" style={{ fontSize: "28px", fontWeight: "400", margin: 0 }}>Agent Settings</h2>
        </div>

        {/* Backend selection */}
        <div>
          <label style={{ display: "block", fontSize: "11px", textTransform: "uppercase", letterSpacing: "0.08em", opacity: 0.6, marginBottom: "12px" }}>
            LLM Provider Backend
          </label>
          <div style={{ display: "flex", gap: "24px" }}>
            <label style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "14px", cursor: "pointer" }}>
              <input
                type="radio"
                name="backend"
                value="gemini"
                checked={backend === "gemini"}
                onChange={() => setBackend("gemini")}
                style={{ accentColor: "#000" }}
              />
              Gemini (Cloud)
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "14px", cursor: "pointer" }}>
              <input
                type="radio"
                name="backend"
                value="vllm"
                checked={backend === "vllm"}
                onChange={() => setBackend("vllm")}
                style={{ accentColor: "#000" }}
              />
              Local vLLM
            </label>
          </div>
        </div>

        {/* vLLM Inputs */}
        {backend === "vllm" && (
          <div style={{ display: "flex", flexDirection: "column", gap: "20px", borderTop: "1px solid var(--line)", paddingTop: "20px" }}>
            <div>
              <label style={{ display: "block", fontSize: "11px", textTransform: "uppercase", letterSpacing: "0.08em", opacity: 0.6, marginBottom: "8px" }}>
                vLLM Server Endpoint
              </label>
              <input
                type="text"
                className="search-field"
                style={{ padding: "10px 14px", fontSize: "14px" }}
                value={vllmUrl}
                onChange={(e) => setVllmUrl(e.target.value)}
                placeholder="http://host.docker.internal:11434/v1"
              />
              <span style={{ fontSize: "12px", color: "var(--muted)", marginTop: "4px", display: "block" }}>
                When the app runs in Docker and Ollama runs natively on your Mac, use <code>http://host.docker.internal:11434/v1</code>.
              </span>
            </div>

            <div>
              <label style={{ display: "block", fontSize: "11px", textTransform: "uppercase", letterSpacing: "0.08em", opacity: 0.6, marginBottom: "8px" }}>
                Active Model Name
              </label>
              <input
                type="text"
                className="search-field"
                style={{ padding: "10px 14px", fontSize: "14px", fontFamily: "monospace" }}
                value={vllmModel}
                onChange={(e) => setVllmModel(e.target.value)}
                placeholder="qwen2.5:3b"
              />
            </div>

            {/* Presets */}
            <div>
              <label style={{ display: "block", fontSize: "11px", textTransform: "uppercase", letterSpacing: "0.08em", opacity: 0.6, marginBottom: "8px" }}>
                Quick Preset Models
              </label>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                <button
                  type="button"
                  onClick={() => selectPreset("qwen2.5:3b")}
                  style={{
                    background: "transparent",
                    border: "1px solid var(--line-strong)",
                    padding: "4px 8px",
                    fontSize: "11px",
                    cursor: "pointer",
                    fontFamily: "var(--sans)",
                  }}
                >
                  Qwen 2.5 3B (Default)
                </button>
                <button
                  type="button"
                  onClick={() => selectPreset("qwen2.5:7b")}
                  style={{
                    background: "transparent",
                    border: "1px solid var(--line-strong)",
                    padding: "4px 8px",
                    fontSize: "11px",
                    cursor: "pointer",
                    fontFamily: "var(--sans)",
                  }}
                >
                  Qwen 2.5 7B (Best)
                </button>
                <button
                  type="button"
                  onClick={() => selectPreset("phi3.5")}
                  style={{
                    background: "transparent",
                    border: "1px solid var(--line-strong)",
                    padding: "4px 8px",
                    fontSize: "11px",
                    cursor: "pointer",
                    fontFamily: "var(--sans)",
                  }}
                >
                  Phi-3.5 (3.8B)
                </button>
              </div>
            </div>

            {/* Test Connection Button */}
            <div>
              <button
                type="button"
                className="btn-ghost"
                onClick={handleTestConnection}
                disabled={testStatus === "testing"}
                style={{ padding: "8px 16px", width: "100%", fontSize: "12px", letterSpacing: "0.02em" }}
              >
                {testStatus === "testing" ? "Testing..." : "Test Server Connection"}
              </button>
              {testStatus && (
                <div
                  style={{
                    marginTop: "8px",
                    padding: "10px",
                    fontSize: "12px",
                    fontFamily: "var(--sans)",
                    border: "1px solid",
                    borderColor:
                      testStatus === "success"
                        ? "#000"
                        : testStatus === "warning"
                        ? "#bbb"
                        : testStatus === "testing"
                        ? "#eee"
                        : "#000",
                    background:
                      testStatus === "success"
                        ? "rgba(0,0,0,0.02)"
                        : testStatus === "error"
                        ? "rgba(0,0,0,0.05)"
                        : "transparent",
                    color: "var(--ink)",
                    whiteSpace: "pre-wrap",
                  }}
                >
                  <strong>
                    {testStatus.toUpperCase()}:{" "}
                  </strong>
                  {testMessage}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Footer actions */}
        <div style={{ display: "flex", gap: "12px", marginTop: "12px", borderTop: "1px solid var(--line)", paddingTop: "24px" }}>
          <button
            type="button"
            className="btn-solid"
            onClick={handleSave}
            disabled={saveStatus === "saving"}
            style={{ flex: 1, height: "40px" }}
          >
            {saveStatus === "saving" ? "Saving..." : saveStatus === "success" ? "Saved!" : "Save Changes"}
          </button>
          <button
            type="button"
            className="btn-ghost"
            onClick={onClose}
            style={{ flex: 1, height: "40px" }}
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
