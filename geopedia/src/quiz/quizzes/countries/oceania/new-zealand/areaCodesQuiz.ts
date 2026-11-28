/**
 * Quiz configuration for New Zealand's five geographic
 * phone codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NEW_ZEALAND_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn New Zealand's five geographic phone codes: ` +
  `03, 04, 06, 07, and 09. Boundaries are approximated ` +
  `using regional and territorial authority boundaries.`;

export const newZealandAreaCodesQuiz: FeatureQuiz = {
  id: "new-zealand-area-codes",
  name: "2-Digit Phone Codes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "new-zealand-area-codes",

  answerProperty: "area_code",
  answerType: "single",

  questions: NEW_ZEALAND_AREA_CODE_QUESTIONS,
};
