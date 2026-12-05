import Button from "../ui/Button";

export default function StartBar({ promise, disabled, onStart }) {
  return (
    <div className="startbar">
      <p>{promise}</p>
      <Button tone="primary" disabled={disabled} onClick={onStart}>Start</Button>
    </div>
  );
}