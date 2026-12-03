import { useState } from 'react';

const hiddenFields = new Set([
  'text', 'content', 'chunk', 'page_content', 'embedding', 'score', 'metadata', 'source',
  'document', 'file_name', 'filename', 'fileName', 'title', 'name',
]);

function readableLabel(key) {
  return key.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function sourceInfo(source, index) {
  if (typeof source === 'string') return { title: source, details: [] };
  if (!source || typeof source !== 'object') return { title: `Source ${index + 1}`, details: [] };

  const fields = {
    ...(source.metadata && typeof source.metadata === 'object' ? source.metadata : {}),
    ...(source.source && typeof source.source === 'object' ? source.source : {}),
    ...source,
  };
  const title = [fields.document, fields.file_name, fields.filename, fields.fileName,
    fields.title, fields.name, fields.source_id, fields.sourceId, fields.id]
    .find((value) => typeof value === 'string' && value.trim());
  const details = Object.entries(fields).filter(([key, value]) => (
    !hiddenFields.has(key) && value !== null && value !== undefined && value !== '' &&
    (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean')
  ));

  return { title: title || `Source ${index + 1}`, details };
}

export default function CitationPanel({ sources = [] }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="citation-disclosure">
      <button
        className="citation-toggle"
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <span aria-hidden="true">▤</span>
        Sources{sources.length ? ` · ${sources.length}` : ''}
        <span className="citation-chevron" aria-hidden="true">{open ? '⌃' : '⌄'}</span>
      </button>
      {open && (
        <section className="citation-panel" aria-label="Sources and references">
          {sources.length ? (
            <ol className="citation-list">
              {sources.map((source, index) => {
                const info = sourceInfo(source, index);
                return (
                  <li className="citation-item" key={`${info.title}-${index}`}>
                    <strong className="citation-title">{info.title}</strong>
                    {info.details.length > 0 && (
                      <dl className="citation-details">
                        {info.details.map(([key, value]) => (
                          <div className="citation-detail" key={key}>
                            <dt>{readableLabel(key)}</dt>
                            <dd>{String(value)}</dd>
                          </div>
                        ))}
                      </dl>
                    )}
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="citation-empty">No source references were returned for this answer.</p>
          )}
        </section>
      )}
    </div>
  );
}
