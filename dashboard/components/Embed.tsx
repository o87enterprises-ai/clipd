"use client";

/** In-app YouTube viewer using the official embed player (privacy-enhanced domain). */
export function Embed({ id, start, end, title, onClose }: {
  id: string; start?: number; end?: number; title: string; onClose: () => void;
}) {
  const q = new URLSearchParams({ rel: "0", modestbranding: "1", autoplay: "1" });
  if (start) q.set("start", String(Math.floor(start)));
  if (end) q.set("end", String(Math.ceil(end)));
  return (
    <div className="modal" onClick={onClose}>
      <div className="modal-body" onClick={(e) => e.stopPropagation()}>
        <div className="row" style={{ alignItems: "center" }}>
          <strong style={{ flex: 1 }}>{title}</strong>
          <button onClick={onClose}>Close</button>
        </div>
        <iframe
          src={`https://www.youtube-nocookie.com/embed/${id}?${q}`}
          title={title}
          allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
          allowFullScreen
        />
      </div>
    </div>
  );
}
