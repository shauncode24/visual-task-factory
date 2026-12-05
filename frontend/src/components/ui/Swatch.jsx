export default function Swatch({ color, hollow }) {
  return <i className={`swatch${hollow ? " hollow" : ""}`} style={{ "--c": color }} />;
}