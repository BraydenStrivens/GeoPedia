/**
 * Defines Australia's two-digit geographic telephone area codes quiz.
 *
 * Uses approximate area code regions derived from state and
 * territory boundaries.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { AUSTRALIA_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Australia's four two-digit geographic telephone area codes. ` +
  `These codes commonly appear on business signs, advertisements, ` +
  `and other signage. Region boundaries are approximated using ` +
  `state and territory boundaries.`;

export const australiaAreaCodesQuiz: FeatureQuiz = {
  id: "australia-area-codes",
  name: "2-Digit Phone Codes",
  description,

  kind: "feature",
  quizTopic: "Area Codes",
  mapId: "australia-area-codes",

  answerProperty: "area_code",
  answerType: "single",

  questions: AUSTRALIA_AREA_CODE_QUESTIONS,
};
