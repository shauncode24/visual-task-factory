import Select from "../ui/Select";
import { useParam } from "../../lib/useParam";

export default function FilterSelect({ name, all, options }) {
  const [value, set] = useParam(name);
  return <Select value={value} onChange={set} options={options} placeholder={all} />;
}