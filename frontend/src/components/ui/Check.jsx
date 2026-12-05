export default function Check({ label, checked, onChange, disabled, children }) {
  return (
    <label className="check">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      {children}<span>{label}</span>
    </label>
  );
}