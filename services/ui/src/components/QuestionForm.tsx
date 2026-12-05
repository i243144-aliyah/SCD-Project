/** Form for answering clarifying questions during a run. */

import { type FormEvent, useState } from "react";

interface Props {
  question: string;
  onSubmit: (answer: string) => void;
}

export default function QuestionForm({ question, onSubmit }: Props) {
  const [answer, setAnswer] = useState("");

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (answer.trim()) {
      onSubmit(answer.trim());
      setAnswer("");
    }
  }

  return (
    <div className="question-form" role="region" aria-label="Clarifying question">
      <p className="question-text">{question}</p>
      <form onSubmit={handleSubmit}>
        <label htmlFor="question-answer">Your answer</label>
        <textarea
          id="question-answer"
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          rows={2}
          required
        />
        <button type="submit" disabled={!answer.trim()}>Submit answer</button>
      </form>
    </div>
  );
}
