/**
 * Owns GeoPedia's feature quiz group editor: the selection being built, the
 * create/edit/apply/save workflow around it, and which saved group is active.
 *
 * The selection is one set of stable feature IDs. The Groups panel derives its
 * property rows, counts, and checkboxes from that set, and the map highlights
 * it while editing, so this hook is the single source of truth for both.
 *
 * Workflow states:
 *
 * | State                          | Buttons                              |
 * | ------------------------------ | ------------------------------------ |
 * | No group                       | Create Group                         |
 * | Editing a new group            | Apply, Save, Cancel                  |
 * | New group applied              | Edit, Save, Cancel                   |
 * | Saved group active             | Edit                                 |
 * | Editing a saved group          | Apply, Delete, Save, Cancel          |
 * | Saved group, changes applied   | Edit, Delete, Save, Cancel           |
 *
 * While editing, the map shows every feature and clicks toggle selection.
 * Apply filters the quiz to the selection without saving it. Every open group
 * shows name and description fields, which hold its Save and Cancel buttons.
 *
 * Leaving a group with unsaved changes is confirmed by the caller, using
 * `hasUnsavedChanges`.
 */

"use client";

import { useMemo, useState } from "react";

import type {
  ActiveQuizGroup,
  QuizGroupSource,
  SavedQuizGroup,
} from "@/quiz/groupings/feature/types";

/**
 * The group currently open in the editor.
 *
 * - `new`: a group that has not been saved yet.
 * - `saved`: changes to an existing saved group.
 */
export type GroupEditorSession =
  { kind: "new" } | { kind: "saved"; groupId: string };

/**
 * Values required by the group editor.
 */
type UseGroupEditorParams = {
  /** Groups saved for this quiz. */
  savedGroups: SavedQuizGroup[];

  /** Creates and persists a new saved group. */
  saveGroup: (
    name: string,
    description: string | undefined,
    source: QuizGroupSource,
  ) => SavedQuizGroup;

  /** Updates an existing saved group. */
  updateGroup: (
    groupId: string,
    name: string,
    description: string | undefined,
    source: QuizGroupSource,
  ) => void;

  /** Permanently removes a saved group. */
  deleteGroup: (groupId: string) => void;

  /** Group currently applied to the quiz. */
  activeGroup: ActiveQuizGroup;

  /** Applies a group to the quiz. */
  applyGroup: (group: ActiveQuizGroup) => void;

  /** Restores the complete unfiltered quiz. */
  resetToFullQuiz: () => void;
};

/**
 * State and controls returned by the group editor.
 */
export type GroupEditor = {
  /** ID of the saved group currently applied, or `null`. */
  activeSavedGroupId: string | null;

  /** Group open in the editor, or `null` when no group is being worked on. */
  session: GroupEditorSession | null;

  /** Saved group open in the editor, when the session is a saved group. */
  editingSavedGroup: SavedQuizGroup | undefined;

  /** Whether edit mode is active: full map, clicks toggle selection. */
  isEditing: boolean;

  /** Feature IDs in the group being built. */
  selectedFeatureIds: ReadonlySet<string>;

  /** Name draft of the open group. */
  groupName: string;

  /** Description draft of the open group. */
  groupDescription: string;

  /** Whether leaving the current group would lose work. */
  hasUnsavedChanges: boolean;

  /** Whether Apply would change the quiz. */
  canApply: boolean;

  /** Whether Save does something. */
  canSave: boolean;

  /** Starts a new group in edit mode. */
  createGroup: () => void;

  /** Enters edit mode for the open group or the active saved group. */
  beginEditing: () => void;

  /** Filters the quiz to the selection and leaves edit mode. */
  apply: () => void;

  /** Stores a new group, or a saved group's changes, and leaves the group. */
  save: () => void;

  /** Discards the open group: back to Full Quiz or the saved version. */
  cancel: () => void;

  /** Deletes the saved group open in the editor. */
  deleteSavedGroup: () => void;

  /** Updates the name draft. */
  setGroupName: (name: string) => void;

  /** Updates the description draft. */
  setGroupDescription: (description: string) => void;

  /** Adds or removes one feature. */
  toggleFeature: (featureId: string) => void;

  /** Adds features to the selection. */
  addFeatures: (featureIds: Iterable<string>) => void;

  /** Removes features from the selection. */
  removeFeatures: (featureIds: Iterable<string>) => void;

  /** Activates or deactivates a saved group, discarding any open group. */
  toggleSavedGroup: (group: SavedQuizGroup) => void;

  /** Restores Full Quiz, discarding any open group. */
  restoreFullQuiz: () => void;
};

/** Empty selection shared by renders without a selection. */
const EMPTY_SELECTION: ReadonlySet<string> = new Set<string>();

/**
 * Whether a set holds exactly the given IDs, ignoring order.
 *
 * @param set - Current selection.
 * @param ids - IDs to compare against.
 * @returns Whether both contain the same IDs.
 */
function hasSameIds(
  set: ReadonlySet<string>,
  ids: readonly string[],
): boolean {
  const uniqueIds = new Set(ids);

  if (uniqueIds.size !== set.size) {
    return false;
  }

  for (const id of uniqueIds) {
    if (!set.has(id)) {
      return false;
    }
  }

  return true;
}

/**
 * Manages the feature quiz group editor.
 *
 * @param params - Saved-group persistence and active-group controls.
 * @returns Group editor state and controls.
 */
export function useGroupEditor({
  savedGroups,
  saveGroup,
  updateGroup,
  deleteGroup,
  activeGroup,
  applyGroup,
  resetToFullQuiz,
}: UseGroupEditorParams): GroupEditor {
  const [activeSavedGroupId, setActiveSavedGroupId] = useState<
    string | null
  >(null);

  const [session, setSession] = useState<GroupEditorSession | null>(
    null,
  );

  const [isEditing, setIsEditing] = useState(false);

  const [selectedFeatureIds, setSelectedFeatureIds] =
    useState<ReadonlySet<string>>(EMPTY_SELECTION);

  const [groupName, setGroupName] = useState("");

  const [groupDescription, setGroupDescription] = useState("");

  /** Saved group open in the editor. */
  const editingSavedGroup = useMemo(
    () =>
      session?.kind === "saved"
        ? savedGroups.find((group) => group.id === session.groupId)
        : undefined,
    [session, savedGroups],
  );

  const hasSelection = selectedFeatureIds.size > 0;

  /**
   * Whether a saved group's draft differs from the saved version in its
   * features, name, or description.
   */
  const hasSavedGroupChanges = useMemo(() => {
    if (!editingSavedGroup) {
      return false;
    }

    return (
      !hasSameIds(
        selectedFeatureIds,
        editingSavedGroup.source.featureIds,
      ) ||
      groupName.trim() !== editingSavedGroup.name ||
      groupDescription.trim() !==
        (editingSavedGroup.description ?? "")
    );
  }, [
    editingSavedGroup,
    selectedFeatureIds,
    groupName,
    groupDescription,
  ]);

  const hasName = groupName.trim().length > 0;

  /*
   * A new group has unsaved work once anything is selected or typed. A saved
   * group has unsaved work once it differs from the saved version.
   */
  const hasUnsavedChanges =
    session?.kind === "new"
      ? hasSelection || hasName || groupDescription.trim().length > 0
      : hasSavedGroupChanges;

  /*
   * Apply must change what the quiz shows: the selection is compared with
   * the applied group. Full Quiz counts as different from any selection.
   */
  const canApply =
    isEditing &&
    hasSelection &&
    (activeGroup.type !== "features" ||
      !hasSameIds(selectedFeatureIds, activeGroup.featureIds));

  /*
   * Saving needs features and a name. A saved group must also have changed.
   */
  const canSave =
    session !== null &&
    hasSelection &&
    hasName &&
    (session.kind === "new" || hasSavedGroupChanges);

  /** Selection as a saveable group source. */
  function getSelectionSource(): QuizGroupSource {
    return {
      type: "features",
      featureIds: Array.from(selectedFeatureIds),
    };
  }

  /** Closes the open group and clears every draft. */
  function endSession(): void {
    setSession(null);
    setIsEditing(false);
    setSelectedFeatureIds(EMPTY_SELECTION);
    setGroupName("");
    setGroupDescription("");
  }

  /**
   * Opens a saved group in edit mode with its features and metadata loaded.
   *
   * @param group - Saved group to edit.
   */
  function startSavedSession(group: SavedQuizGroup): void {
    setSession({ kind: "saved", groupId: group.id });
    setSelectedFeatureIds(new Set(group.source.featureIds));
    setGroupName(group.name);
    setGroupDescription(group.description ?? "");
    setIsEditing(true);
  }

  function createGroup(): void {
    endSession();

    setActiveSavedGroupId(null);
    resetToFullQuiz();

    setSession({ kind: "new" });
    setIsEditing(true);
  }

  function beginEditing(): void {
    if (session) {
      setIsEditing(true);

      return;
    }

    const activeSavedGroup = savedGroups.find(
      (group) => group.id === activeSavedGroupId,
    );

    if (activeSavedGroup) {
      startSavedSession(activeSavedGroup);
    }
  }

  function apply(): void {
    if (!canApply) {
      return;
    }

    applyGroup(getSelectionSource());
    setIsEditing(false);
  }

  function save(): void {
    if (!canSave) {
      return;
    }

    const source = getSelectionSource();

    if (session?.kind === "new") {
      const savedGroup = saveGroup(
        groupName,
        groupDescription,
        source,
      );

      setActiveSavedGroupId(savedGroup.id);
    } else if (editingSavedGroup) {
      updateGroup(
        editingSavedGroup.id,
        groupName,
        groupDescription,
        source,
      );
    } else {
      return;
    }

    applyGroup(source);
    endSession();
  }

  function cancel(): void {
    if (editingSavedGroup) {
      applyGroup(editingSavedGroup.source);
    } else {
      setActiveSavedGroupId(null);
      resetToFullQuiz();
    }

    endSession();
  }

  function deleteSavedGroup(): void {
    if (!editingSavedGroup) {
      return;
    }

    deleteGroup(editingSavedGroup.id);

    endSession();
    setActiveSavedGroupId(null);
    resetToFullQuiz();
  }

  function toggleFeature(featureId: string): void {
    setSelectedFeatureIds((previous) => {
      const next = new Set(previous);

      if (next.has(featureId)) {
        next.delete(featureId);
      } else {
        next.add(featureId);
      }

      return next;
    });
  }

  function addFeatures(featureIds: Iterable<string>): void {
    setSelectedFeatureIds((previous) => {
      const next = new Set(previous);

      for (const featureId of featureIds) {
        next.add(featureId);
      }

      return next;
    });
  }

  function removeFeatures(featureIds: Iterable<string>): void {
    setSelectedFeatureIds((previous) => {
      const next = new Set(previous);

      for (const featureId of featureIds) {
        next.delete(featureId);
      }

      return next;
    });
  }

  function toggleSavedGroup(group: SavedQuizGroup): void {
    endSession();

    if (activeSavedGroupId === group.id) {
      setActiveSavedGroupId(null);
      resetToFullQuiz();

      return;
    }

    setActiveSavedGroupId(group.id);
    applyGroup(group.source);
  }

  function restoreFullQuiz(): void {
    endSession();

    setActiveSavedGroupId(null);
    resetToFullQuiz();
  }

  return {
    activeSavedGroupId,
    session,
    editingSavedGroup,
    isEditing,
    selectedFeatureIds,
    groupName,
    groupDescription,

    hasUnsavedChanges,
    canApply,
    canSave,

    createGroup,
    beginEditing,
    apply,
    save,
    cancel,
    deleteSavedGroup,
    setGroupName,
    setGroupDescription,

    toggleFeature,
    addFeatures,
    removeFeatures,

    toggleSavedGroup,
    restoreFullQuiz,
  };
}
