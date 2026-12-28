/**
 * Displays the group editor's workflow buttons.
 *
 * | State                         | Buttons                      |
 * | ----------------------------- | ---------------------------- |
 * | Editing a new group           | Apply, Save, Cancel          |
 * | New group applied             | Edit, Save, Cancel           |
 * | Editing a saved group         | Apply, Delete, Save, Cancel  |
 * | Saved group, changes applied  | Edit, Delete, Save, Cancel   |
 *
 * Save and Cancel sit in the group's name and description box, which is shown
 * as soon as a group is opened.
 */

"use client";

import GroupMetadataFields from "../../shared/GroupMetadataFields";

/**
 * Props required by the group editor actions.
 */
type GroupEditorActionsProps = {
  /** Whether edit mode is active. */
  isEditing: boolean;

  /** Whether the open group is an existing saved group. */
  isSavedGroup: boolean;

  /** Whether Apply would change the quiz. */
  canApply: boolean;

  /** Whether Save does something. */
  canSave: boolean;

  /** Name draft of the open group. */
  groupName: string;

  /** Description draft of the open group. */
  groupDescription: string;

  /** Filters the quiz to the selection and leaves edit mode. */
  onApply: () => void;

  /** Enters edit mode. */
  onEdit: () => void;

  /** Stores the group. */
  onSave: () => void;

  /** Discards the open group. */
  onCancel: () => void;

  /** Deletes the saved group. */
  onDelete: () => void;

  /** Updates the name draft. */
  onGroupNameChange: (name: string) => void;

  /** Updates the description draft. */
  onGroupDescriptionChange: (description: string) => void;
};

/**
 * Classes for a primary button, enabled or disabled.
 *
 * @param isEnabled - Whether the button can be clicked.
 * @returns Tailwind classes.
 */
function getPrimaryButtonClassName(isEnabled: boolean): string {
  return [
    "flex-1 rounded-lg border px-3 py-2",
    "text-sm font-semibold transition-colors",
    "focus-visible:outline-none focus-visible:ring-2",
    "focus-visible:ring-focus",
    isEnabled
      ? [
          "border-brand bg-button text-button-text",
          "hover:border-brand-hover-strong hover:bg-button-hover",
        ].join(" ")
      : "cursor-default border-border bg-disabled text-disabled-text",
  ].join(" ");
}

/**
 * Displays Apply or Edit, Delete, and the name and description box with Save
 * and Cancel.
 *
 * @param props - Workflow state, enable flags, and callbacks.
 * @returns The group editor buttons.
 */
export default function GroupEditorActions({
  isEditing,
  isSavedGroup,
  canApply,
  canSave,
  groupName,
  groupDescription,
  onApply,
  onEdit,
  onSave,
  onCancel,
  onDelete,
  onGroupNameChange,
  onGroupDescriptionChange,
}: GroupEditorActionsProps) {
  return (
    <div className="mt-3 space-y-3">
      <div className="flex gap-2">
        {/* Apply while editing, Edit otherwise */}
        {isEditing ? (
          <button
            type="button"
            disabled={!canApply}
            onClick={onApply}
            className={getPrimaryButtonClassName(canApply)}
          >
            Apply
          </button>
        ) : (
          <button
            type="button"
            onClick={onEdit}
            className={getPrimaryButtonClassName(true)}
          >
            Edit
          </button>
        )}

        {/* Delete saved group */}
        {isSavedGroup && (
          <button
            type="button"
            onClick={onDelete}
            title="Delete saved group"
            aria-label="Delete saved group"
            className="
              flex h-9 w-9 shrink-0 items-center justify-center
              rounded-lg border border-danger
              bg-danger text-danger-text transition-colors
              hover:bg-danger-hover
              focus-visible:outline-none focus-visible:ring-2
              focus-visible:ring-focus
            "
          >
            {/* Trash icon */}
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className="h-4 w-4"
              aria-hidden="true"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M3 6h18"
              />

              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M8 6V4h8v2"
              />

              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M19 6l-1 14H6L5 6"
              />
            </svg>
          </button>
        )}
      </div>

      {/* Name, description, Save, and Cancel */}
      <div className="rounded-lg border border-border bg-surface-muted p-3">
        <GroupMetadataFields
          name={groupName}
          description={groupDescription}
          onNameChange={onGroupNameChange}
          onDescriptionChange={onGroupDescriptionChange}
        />

        <div className="mt-2 flex items-center justify-end gap-2">
          {/* Discard the open group */}
          <button
            type="button"
            onClick={onCancel}
            className="
              rounded-md bg-danger px-3 py-1
              text-xs font-semibold text-danger-text
              transition-colors
              hover:bg-danger-hover
              focus-visible:outline-none focus-visible:ring-2
              focus-visible:ring-focus
            "
          >
            Cancel
          </button>

          {/* Store the group */}
          <button
            type="button"
            disabled={!canSave}
            onClick={onSave}
            className={[
              "rounded-md border px-3 py-1",
              "text-xs font-semibold transition-colors",
              "focus-visible:outline-none focus-visible:ring-2",
              "focus-visible:ring-focus",
              canSave
                ? [
                    "border-brand bg-button text-button-text",
                    "hover:border-brand-hover-strong hover:bg-button-hover",
                  ].join(" ")
                : "cursor-default border-border bg-disabled text-disabled-text",
            ].join(" ")}
          >
            Save
          </button>
        </div>
      </div>
    </div>
  );
}
