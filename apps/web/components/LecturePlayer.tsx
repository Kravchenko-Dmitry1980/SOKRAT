"use client";

import { useEffect, useRef, useState } from "react";

import type { ContextSelection } from "../lib/api/dialogue";
import type { MediaAssetView, TranscriptSegment } from "../lib/api/learning";

type LecturePlayerProps = {
  editionId: string;
  media: MediaAssetView;
  segments: TranscriptSegment[];
  onAskAbout: (context: ContextSelection) => void;
  resumeTimeMs?: number;
  onSavePosition?: (mediaId: string, timeMs: number) => void | Promise<void>;
  progressStatus?: string;
  savingProgress?: boolean;
};

function formatTime(milliseconds: number): string {
  const seconds = Math.floor(milliseconds / 1000);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainder = seconds % 60;
  return hours > 0
    ? `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`
    : `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
}

function mediaUrl(mediaId: string): string {
  return `/api/v1/media/${encodeURIComponent(mediaId)}/file`;
}

function captionsUrl(mediaId: string): string {
  return `/api/v1/media/${encodeURIComponent(mediaId)}/captions`;
}

export function LecturePlayer({
  editionId,
  media,
  segments,
  onAskAbout,
  resumeTimeMs,
  onSavePosition,
  progressStatus,
  savingProgress = false,
}: LecturePlayerProps) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const pendingResumeMs = useRef<number | null>(null);
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const isVideo = media.media_type.startsWith("video/");

  useEffect(() => {
    if (resumeTimeMs === undefined) return;
    const player = videoRef.current ?? audioRef.current;
    if (!player) return;
    pendingResumeMs.current = resumeTimeMs;
    setCurrentTimeMs(resumeTimeMs);
    const restore = () => {
      if (player.readyState < 2 || !Number.isFinite(player.duration)) return;
      const requested = resumeTimeMs / 1000;
      const safeMaximum = Number.isFinite(player.duration)
        ? Math.max(0, player.duration - 0.05)
        : 0;
      try {
        player.currentTime = Math.min(requested, safeMaximum);
      } catch {
        return;
      }
    };
    const confirmResume = () => {
      const targetMs = pendingResumeMs.current;
      if (targetMs === null) return;
      if (Math.abs(player.currentTime * 1000 - targetMs) <= 250) {
        pendingResumeMs.current = null;
        setCurrentTimeMs(Math.floor(player.currentTime * 1000));
      } else {
        restore();
      }
    };
    player.addEventListener("loadedmetadata", restore);
    player.addEventListener("loadeddata", restore);
    player.addEventListener("canplay", restore);
    player.addEventListener("canplaythrough", restore);
    player.addEventListener("progress", restore);
    player.addEventListener("seeked", confirmResume);
    if (player.readyState >= 2) restore();
    else player.load();
    let attempts = 0;
    const retryTimer = window.setInterval(() => {
      attempts += 1;
      restore();
      confirmResume();
      if (pendingResumeMs.current === null || attempts >= 50) {
        window.clearInterval(retryTimer);
      }
    }, 100);
    return () => {
      window.clearInterval(retryTimer);
      player.removeEventListener("loadedmetadata", restore);
      player.removeEventListener("loadeddata", restore);
      player.removeEventListener("canplay", restore);
      player.removeEventListener("canplaythrough", restore);
      player.removeEventListener("progress", restore);
      player.removeEventListener("seeked", confirmResume);
    };
  }, [resumeTimeMs]);

  const updateCurrentTime = (player: HTMLMediaElement) => {
    if (pendingResumeMs.current !== null) {
      const targetMs = pendingResumeMs.current;
      if (Math.abs(player.currentTime * 1000 - targetMs) <= 250) {
        pendingResumeMs.current = null;
      } else {
        return;
      }
    }
    if (Number.isFinite(player.currentTime)) {
      setCurrentTimeMs(Math.floor(player.currentTime * 1000));
    }
  };

  const seek = (startMs: number) => {
    const player = videoRef.current ?? audioRef.current;
    if (!player) return;
    pendingResumeMs.current = null;
    const move = () => {
      player.currentTime = startMs / 1000;
      player.focus();
    };
    if (Number.isFinite(player.duration)) {
      move();
      return;
    }
    player.addEventListener("loadedmetadata", move, { once: true });
    player.load();
  };

  const askAbout = (segment: TranscriptSegment) => {
    onAskAbout({
      edition_id: editionId,
      locator: {
        kind: "media",
        media_id: media.id,
        start_ms: segment.start_ms,
        end_ms: segment.end_ms,
      },
      time_ms: segment.start_ms,
    });
  };

  const source = <source src={mediaUrl(media.id)} type={media.media_type} />;
  return (
    <section className="lecture-player" aria-labelledby={`media-${media.id}-title`}>
      <div className="lesson-media-heading">
        <div>
          <p className="eyebrow">Защищённая лекция</p>
          <h3 id={`media-${media.id}-title`}>Медиафрагмент</h3>
        </div>
        <p className="media-duration">Длительность {formatTime(media.duration_ms)}</p>
      </div>
      <div className="lesson-media-frame">
        {isVideo ? (
          <video
            controls
            playsInline
            onTimeUpdate={(event) => updateCurrentTime(event.currentTarget)}
            preload="none"
            ref={videoRef}
            aria-label="Защищённое видео урока"
          >
            {source}
            <track
              default
              kind="captions"
              label="Русские субтитры"
              src={captionsUrl(media.id)}
              srcLang="ru"
            />
          </video>
        ) : (
          <audio
            controls
            onTimeUpdate={(event) => updateCurrentTime(event.currentTarget)}
            preload="none"
            ref={audioRef}
            aria-label="Защищённое аудио урока"
          >
            {source}
            <track
              default
              kind="captions"
              label="Русские субтитры"
              src={captionsUrl(media.id)}
              srcLang="ru"
            />
          </audio>
        )}
      </div>
      {onSavePosition ? (
        <div className="media-progress-actions">
          <p className="reader-meta">Текущая позиция: {formatTime(currentTimeMs)}</p>
          {resumeTimeMs !== undefined ? (
            <button className="button-secondary" onClick={() => seek(resumeTimeMs)} type="button">
              Вернуться к сохранённой позиции
            </button>
          ) : null}
          <button
            className="button-secondary"
            disabled={savingProgress}
            onClick={() => void onSavePosition(media.id, currentTimeMs)}
            type="button"
          >
            {savingProgress ? "Сохраняем позицию…" : "Сохранить позицию лекции"}
          </button>
          {progressStatus ? (
            <p className="auth-hint" role="status">
              {progressStatus}
            </p>
          ) : null}
        </div>
      ) : null}
      <div className="transcript-heading">
        <h3>Расшифровка и таймкоды</h3>
        <p>Текст и переход к фрагменту доступны только при действующем праве на медиа.</p>
      </div>
      {segments.length ? (
        <ol className="transcript-list">
          {segments.map((segment) => {
            const label = formatTime(segment.start_ms);
            return (
              <li className="transcript-segment" key={`${segment.start_ms}-${segment.end_ms}`}>
                <p className="transcript-time">{label}</p>
                <p className="transcript-text">{segment.text}</p>
                <div className="transcript-actions">
                  <button
                    className="button-secondary"
                    onClick={() => seek(segment.start_ms)}
                    type="button"
                  >
                    Перейти к фрагменту {label}
                  </button>
                  <button
                    className="button-secondary"
                    onClick={() => askAbout(segment)}
                    type="button"
                  >
                    Спросить по фрагменту {label}
                  </button>
                </div>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="socrates-note" role="note">
          Для этого медиа пока нет опубликованной расшифровки.
        </p>
      )}
    </section>
  );
}
