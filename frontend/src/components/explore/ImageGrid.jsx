import ImageCard from "./ImageCard";

export default function ImageGrid({ items, run }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {items.map((c) => <ImageCard key={c.scene_id} card={c} run={run} />)}
    </div>
  );
}