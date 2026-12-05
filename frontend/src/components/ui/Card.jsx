export default function Card({ num, title, right, children, flush, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || right) && (
        <header className="card-head">
          <h2>{num != null && <span className="num">{num}</span>}{title}</h2>
          {right}
        </header>
      )}
      {flush ? children : <div className="card-body">{children}</div>}
    </section>
  );
}