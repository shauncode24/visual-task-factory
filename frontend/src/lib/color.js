/** Reads a colour from theme.css. Works in SVG fill/stroke and inline styles. */
export const cv = (name) => `rgb(var(--color-${name}))`;

const KNOWN = ["gemini", "ollama", "groq"];
export function modelColor(model) {
  const provider = model.split("/")[0];
  return `rgb(var(--model-${KNOWN.includes(provider) ? provider : "other"}))`;
}