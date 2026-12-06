const HEX = { gemini: "#0072b2", ollama: "#e69f00", groq: "#cc79a7", nvidia: "#009e73", other: "#78788c" };
export const modelColor = (id) => HEX[id.split("/")[0]] ?? HEX.other;