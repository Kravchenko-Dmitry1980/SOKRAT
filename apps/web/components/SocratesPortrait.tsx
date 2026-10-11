type SocratesPortraitProps = {
  busy?: boolean;
};

export function SocratesPortrait({ busy = false }: SocratesPortraitProps) {
  return (
    <div
      className={busy ? "socrates-portrait is-thinking" : "socrates-portrait"}
      role="img"
      aria-label="Сократ, ИИ-помощник"
    >
      <span aria-hidden="true">Σ</span>
    </div>
  );
}
