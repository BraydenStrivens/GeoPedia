/**
 * Asks the user to confirm discarding unsaved quiz-group changes.
 *
 * Shown when an action would leave a group with unsaved work: picking another
 * saved group, Full Quiz, or the overlay's back link.
 */

"use client";

import { useEffect } from "react";

/**
 * Props required by the discard-changes modal.
 */
type DiscardChangesModalProps = {
  /** Discards the unsaved changes and continues with the pending action. */
  onDiscard: () => void;

  /** Closes the modal and keeps the unsaved changes. */
  onKeepEditing: () => void;
};

/**
 * Displays a centred confirmation dialog over the quiz map.
 *
 * Escape and clicks on the backdrop keep editing, so the unsaved work is only
 * lost through the explicit Discard button.
 *
 * @param props - Confirmation callbacks.
 * @returns The confirmation dialog.
 */
export default function DiscardChangesModal({
  onDiscard,
  onKeepEditing,
}: DiscardChangesModalProps) {
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent): void {
      if (event.key === "Escape") {
        onKeepEditing();
      }
    }

    window.addEventListener("keydown", handleKeyDown);

    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onKeepEditing]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40"
      onClick={onKeepEditing}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="discard-changes-title"
        aria-describedby="discard-changes-description"
        onClick={(event) => event.stopPropagation()}
        className="
          w-80 rounded-xl border border-border
          bg-surface px-5 py-4 shadow-lg
        "
      >
        <h2
          id="discard-changes-title"
          className="text-base font-bold text-text"
        >
          Discard unsaved changes?
        </h2>

        <p
          id="discard-changes-description"
          className="mt-1 text-xs leading-relaxed text-text-secondary"
        >
          The group you are editing has changes that have not been
          saved. They will be lost if you continue.
        </p>

        <div className="mt-4 flex gap-2">
          {/* Keep editing */}
          <button
            type="button"
            autoFocus
            onClick={onKeepEditing}
            className="
              flex-1 rounded-lg border border-brand
              bg-button px-3 py-2
              text-sm font-semibold text-button-text
              transition-colors
              hover:border-brand-hover-strong hover:bg-button-hover
              focus-visible:outline-none focus-visible:ring-2
              focus-visible:ring-focus
            "
          >
            Keep editing
          </button>

          {/* Discard changes */}
          <button
            type="button"
            onClick={onDiscard}
            className="
              flex-1 rounded-lg border border-danger
              bg-danger px-3 py-2
              text-sm font-semibold text-danger-text
              transition-colors
              hover:bg-danger-hover
              focus-visible:outline-none focus-visible:ring-2
              focus-visible:ring-focus
            "
          >
            Discard changes
          </button>
        </div>
      </div>
    </div>
  );
}
