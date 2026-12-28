"use client";

/**
 * Lets quiz overlay links ask before leaving a page with unsaved work.
 *
 * Feature quizzes provide this context while the group editor holds unsaved
 * changes, so the overlay's back link can show the same "Discard changes"
 * confirmation as the Groups panel. Quizzes without a group editor provide
 * nothing, and links navigate normally.
 */

import { createContext, useContext } from "react";

/**
 * Leave-confirmation controls provided by a quiz client.
 */
export type QuizLeaveGuard = {
  /** Whether leaving now would discard unsaved work. */
  hasUnsavedChanges: boolean;

  /**
   * Runs an action once the user confirms discarding unsaved work, or
   * immediately when there is nothing to discard.
   */
  requestLeave: (action: () => void) => void;
};

/** Leave guard of the current quiz, or `null` when it has none. */
export const QuizLeaveGuardContext =
  createContext<QuizLeaveGuard | null>(null);

/**
 * Reads the current quiz's leave guard.
 *
 * @returns The leave guard, or `null` when the quiz has none.
 */
export function useQuizLeaveGuard(): QuizLeaveGuard | null {
  return useContext(QuizLeaveGuardContext);
}
