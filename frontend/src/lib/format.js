// Turns a candidate_id like "Jane_Doe_TEC_0042" into a readable name ("Jane Doe")
// and a separate reference code ("TEC 0042"). Falls back gracefully for ids that
// don't follow the Name_CODE_NNNN convention.
export function parseCandidate(id) {
  if (!id) return { name: "Unknown candidate", code: "" };

  const tokens = String(id).split("_").filter(Boolean);
  const nameTokens = [];
  const codeTokens = [];
  let inCode = false;

  for (const tok of tokens) {
    const isCode = /^[A-Z0-9]{2,}$/.test(tok) || /^\d+$/.test(tok);
    if (!inCode && isCode && nameTokens.length > 0) inCode = true;
    if (inCode) codeTokens.push(tok);
    else nameTokens.push(tok);
  }

  const name = (nameTokens.length ? nameTokens : tokens).join(" ");
  return { name, code: codeTokens.join(" ") };
}
