/**
 * Geographic telephone area code quiz question data for Australia.
 *
 * Contains the four two-digit geographic telephone area codes.
 * Area codes are stored as strings to preserve leading zeros.
 */

import type { FeatureQuizQuestion } from "@/types/quiz";

export const AUSTRALIA_AREA_CODE_QUESTIONS: FeatureQuizQuestion[] = [
  { answer: "02" },
  { answer: "03" },
  { answer: "07" },
  { answer: "08" },
];
