import { useEffect, useRef, useState } from 'react';
import { getAnswer, getErrorMessage, getSources, sendQuestion } from './api.js';
import MarkdownMessage from './MarkdownMessage.jsx';
import CitationPanel from './CitationPanel.jsx';

const suggestions = [
  { icon: '✓', title: 'Check a policy', prompt: 'Does this policy address data retention requirements?' },
  { icon: '§', title: 'Find a requirement', prompt: 'What does this document require employees to do?' },
  { icon: '⌕', title: 'Find a gap', prompt: 'Identify any gaps or exceptions in this document.' },
  { icon: '↔', title: 'Compare documents', prompt: 'Compare these documents for conflicting requirements.' },
];

export default function App() {
  const [sending, setSending] = useState(false);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [theme, setTheme] = useState(() => localStorage.getItem('chat-theme') || 'light');
  const [largeText, setLargeText] = useState(false);
  const messageEnd = useRef(null);
  const composer = useRef(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('chat-theme', theme);
  }, [theme]);

  async function handleSend(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || sending) return;
    setQuestion('');
    setMessages((items) => [...items, { role: 'user', text }]);
    setSending(true);
    requestAnimationFrame(() => messageEnd.current?.scrollIntoView({ behavior: 'smooth' }));
    try {
      const result = await sendQuestion(text);
      const answer = getAnswer(result);
      if (!answer) throw new Error('The response did not include an answer.');
      setMessages((items) => [...items, { role: 'assistant', text: answer, sources: getSources(result) }]);
    } catch (err) {
      setMessages((items) => [...items, { role: 'assistant', text: `I couldn’t get an answer: ${getErrorMessage(err)}`, failed: true }]);
    } finally {
      setSending(false);
      requestAnimationFrame(() => messageEnd.current?.scrollIntoView({ behavior: 'smooth' }));
      composer.current?.focus();
    }
  }

  function startPrompt(prompt) {
    setQuestion(prompt);
    composer.current?.focus();
  }

  return (
    <main className={`app-shell${largeText ? ' large-text' : ''}`}>
      <a className="skip-link" href="#question">Skip to message box</a>
      <header className="topbar">
        <a className="brand" href="#top" aria-label="Compliance Check home">
          <span className="brand-mark" aria-hidden="true">✳</span><span>Compliance<span className="brand-light">Check</span></span>
        </a>
        <div className="toolbar" aria-label="Display settings">
          <button className="icon-button" type="button" onClick={() => setLargeText((value) => !value)} aria-pressed={largeText} aria-label={largeText ? 'Use standard text size' : 'Use larger text'} title="Text size">Aa</button>
          <button className="icon-button theme-button" type="button" onClick={() => setTheme((value) => value === 'light' ? 'dark' : 'light')} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`} title="Toggle theme">
            <span aria-hidden="true">{theme === 'light' ? '☾' : '☀'}</span>
          </button>
        </div>
      </header>

      <section className="chat-area" id="top" aria-label="Chat">
        {messages.length === 0 ? (
          <div className="welcome">
            <div className="hello-spark" aria-hidden="true">✦</div>
            <p className="eyebrow">COMPLIANCE DOCUMENT REVIEW</p>
            <h1>Review your documents.<br /><span>Find the answers that matter.</span></h1>
            <p className="welcome-copy">Ask about obligations, controls, exceptions, or potential gaps. Answers are grounded in the documents you provide.</p>
            <div className="suggestions" aria-label="Try asking about">
              {suggestions.map((item) => (
                <button className="suggestion" type="button" key={item.title} onClick={() => startPrompt(item.prompt)}>
                  <span className="suggestion-icon" aria-hidden="true">{item.icon}</span>
                  <span>{item.title}</span><span className="suggestion-arrow" aria-hidden="true">↗</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="message-list" aria-live="polite" aria-relevant="additions text">
            {messages.map((message, index) => (
              <article className={`message ${message.role}${message.failed ? ' failed' : ''}`} key={`${index}-${message.role}`}>
                {message.role === 'assistant' && <span className="assistant-avatar" aria-hidden="true">✳</span>}
                <div className="message-content"><span className="message-label">{message.role === 'user' ? 'You' : 'Review'}</span>{message.role === 'assistant' ? <><MarkdownMessage>{message.text}</MarkdownMessage>{!message.failed && <CitationPanel sources={message.sources} />}</> : <p>{message.text}</p>}</div>
              </article>
            ))}
            {sending && <div className="message assistant pending" role="status"><span className="assistant-avatar" aria-hidden="true">✳</span><div className="message-content"><span className="message-label">Review</span><p><span className="typing-dots" aria-hidden="true"><i /><i /><i /></span><span className="visually-hidden">Reviewing</span></p></div></div>}
            <div ref={messageEnd} />
          </div>
        )}
      </section>

      <footer className="composer-wrap">
        <form className="composer" onSubmit={handleSend}>
          <label className="visually-hidden" htmlFor="question">Ask a compliance question</label>
          <textarea ref={composer} id="question" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask a compliance question…" rows="1" disabled={sending} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); event.currentTarget.form.requestSubmit(); } }} />
          <button className="send-button" type="submit" disabled={!question.trim() || sending} aria-label="Send message" title="Send message"><span aria-hidden="true">↑</span></button>
        </form>
        <p className="composer-hint">Press <kbd>Enter</kbd> to send <span aria-hidden="true">·</span> <kbd>Shift + Enter</kbd> for a new line</p>
      </footer>
    </main>
  );
}
