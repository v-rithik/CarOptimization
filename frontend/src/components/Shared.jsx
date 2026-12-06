export const SOURCES = {
  ref: ['Reference', 'Reference template; external source verification is still required'],
  model: ['Modelled', 'Calculated or estimated by the mathematical model'],
  assumed: ['Assumed', 'An engineering assumption'],
  user: ['User input', 'Edited value supplied by the user'],
};

export function Tag({ source = 'ref' }) {
  const [label, title] = SOURCES[source] || SOURCES.ref;
  return <span className={'tag tag-' + source} title={title}>{label}</span>;
}

export function Panel({ id, title, description, children, className = '' }) {
  return <section id={id} className={'panel ' + className}>
    <div className="panel-heading"><h2>{title}</h2>{description && <p>{description}</p>}</div>
    {children}
  </section>;
}

export function Notice({ type = 'info', message, details = [], onDismiss }) {
  if (!message) return null;
  return <div className={'notice notice-' + type} role={type === 'danger' ? 'alert' : 'status'}>
    <div><strong>{message}</strong>{details.length > 0 && <ul>{details.map((item, i) => <li key={i}>{item}</li>)}</ul>}</div>
    {onDismiss && <button className="dismiss" aria-label="Dismiss notification" onClick={onDismiss}>×</button>}
  </div>;
}
