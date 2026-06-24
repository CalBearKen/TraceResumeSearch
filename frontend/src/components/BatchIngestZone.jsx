import React, { useState } from "react";
import { UploadCloud } from "lucide-react";

const BatchIngestZone = () => {
  const [status, setStatus] = useState("");
  const [progress, setProgress] = useState(0);
  const [hover, setHover] = useState(false);

  const handleDrop = async (e) => {
    e.preventDefault();
    setHover(false);
    setStatus("Scanning dropped items…");
    setProgress(5);

    const items = Array.from(e.dataTransfer.items || []);
    const fileList = [];

    // Helper to recursively traverse files and directories
    const traverseEntry = async (entry) => {
      if (entry.isFile) {
        const file = await new Promise((resolve, reject) => {
          entry.file(resolve, reject);
        });
        fileList.push(file);
      } else if (entry.isDirectory) {
        const dirReader = entry.createReader();
        const readAllEntries = async () => {
          const entries = await new Promise((resolve, reject) => {
            dirReader.readEntries(resolve, reject);
          });
          if (entries.length > 0) {
            for (const childEntry of entries) {
              await traverseEntry(childEntry);
            }
            await readAllEntries(); // Loop to get more entries (browser chunking)
          }
        };
        await readAllEntries();
      }
    };

    try {
      for (const item of items) {
        const entry = item.webkitGetAsEntry();
        if (entry) {
          await traverseEntry(entry);
        }
      }

      if (fileList.length === 0) {
        // Fallback to basic files transfer if webkitGetAsEntry is not supported
        const files = Array.from(e.dataTransfer.files || []);
        fileList.push(...files);
      }

      if (fileList.length > 10000) {
        setStatus(
          `Rejected: ${fileList.length} files detected. Maximum limit is 10,000 files.`
        );
        setProgress(0);
        return;
      }

      const validFiles = fileList.filter((f) => {
        const ext = f.name.split(".").pop().toLowerCase();
        return ["pdf", "docx", "txt", "zip"].includes(ext);
      });

      if (validFiles.length === 0) {
        setStatus("No valid PDF, DOCX, TXT, or ZIP files found.");
        setProgress(0);
        return;
      }

      setStatus(`Uploading ${validFiles.length} files…`);
      setProgress(20);

      const formData = new FormData();
      validFiles.forEach((f) => formData.append("files", f));

      // Use relative URL to prevent localhost CORS/Network issues when accessing from IP/hostnames
      const res = await fetch("/api/upload/batch", {
        method: "POST",
        body: formData,
      });
      const data = await res.json();

      if (res.ok) {
        setStatus(
          `Ingested ${data.chunks_ingested} chunks from ${data.files_processed} files.`
        );
        setProgress(100);
      } else {
        setStatus(`Error: ${data.detail || "Ingestion failed."}`);
        setProgress(0);
      }
    } catch (err) {
      console.error(err);
      setStatus("Error during ingestion.");
      setProgress(0);
    }
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setHover(true);
      }}
      onDragLeave={() => setHover(false)}
      onDrop={handleDrop}
      style={{
        border: `1px dashed ${hover ? "var(--ink)" : "var(--line-strong)"}`,
        padding: "28px",
        textAlign: "center",
        background: hover ? "rgba(0,0,0,0.03)" : "transparent",
        cursor: "pointer",
        transition: "border-color 0.25s ease, background 0.25s ease",
      }}
    >
      <UploadCloud
        size={26}
        strokeWidth={1.4}
        color="#000"
        style={{ marginBottom: 12, opacity: 0.7 }}
      />
      <div style={{ fontSize: "15px" }}>
        Drop resumes or a ZIP archive to index
      </div>
      <div
        className="eyebrow"
        style={{ marginTop: 8, opacity: 0.45 }}
      >
        PDF · DOCX · TXT · ZIP
      </div>
      {status && (
        <div
          style={{
            color: "var(--muted)",
            fontSize: 13,
            marginTop: 14,
            fontFamily: "var(--sans)",
          }}
        >
          {status}
        </div>
      )}
      {progress > 0 && progress < 100 && (
        <div
          style={{
            width: "100%",
            background: "rgba(0,0,0,0.1)",
            height: 2,
            marginTop: 14,
          }}
        >
          <div
            style={{
              width: `${progress}%`,
              background: "#000",
              height: "100%",
              transition: "width 0.3s",
            }}
          />
        </div>
      )}
    </div>
  );
};

export default BatchIngestZone;
