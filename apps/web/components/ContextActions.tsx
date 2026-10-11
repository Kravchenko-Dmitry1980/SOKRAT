import type { Citation, ContextSelection } from "../lib/api/dialogue";

type ContextActionsProps = {
  citation: Citation;
  onOpenSource: (citation: Citation) => void;
  onAskAbout: (context: ContextSelection) => void;
};

export function ContextActions({ citation, onOpenSource, onAskAbout }: ContextActionsProps) {
  return (
    <div className="context-actions">
      <button className="source-action" onClick={() => onOpenSource(citation)} type="button">
        Показать источник
      </button>
      <button
        className="source-action"
        onClick={() =>
          onAskAbout({
            edition_id: citation.edition_id,
            fragment_id: citation.fragment_id,
            locator: citation.locator,
          })
        }
        type="button"
      >
        Спросить об этом фрагменте
      </button>
    </div>
  );
}
