import React from 'react';
import { FileText } from 'lucide-react';

export default function DocumentLibrary({ documents = [], activeWorkspace }) {
  return <section className="tl-register" aria-labelledby="tl-register-title">
    <header><div><h2 id="tl-register-title">Source register</h2><p>Documents retained in {activeWorkspace?.name || 'this workspace'}. Authority is declared at ingestion, not independently verified.</p></div><span>{documents.length} retained source{documents.length === 1 ? '' : 's'}</span></header>
    {documents.length === 0 ? <div className="tl-register-empty" role="status"><FileText aria-hidden="true"/><div><h3>No documents yet</h3><p>Add a note, Markdown file, CSV, or text document to start reviewing evidence.</p></div></div> : <ol className="tl-register-list" aria-label="Retained sources">
      {documents.map((document,index)=><li key={document.id} className="tl-register-row"><span className="tl-register-index" aria-hidden="true">{String(index+1).padStart(2,'0')}</span><div className="tl-register-name"><h3>{document.title || 'Untitled source'}</h3><p>{document.filename || 'Uploaded document'}</p><details><summary>Document identifier</summary><code>{document.id}</code></details></div><dl className="tl-register-meta"><div><dt>Declared authority</dt><dd>{document.authority_level || 'Unknown'}</dd></div><div><dt>Ingestion state</dt><dd>{document.ingestion_status || 'Not reported'}</dd></div></dl></li>)}
    </ol>}
  </section>;
}
