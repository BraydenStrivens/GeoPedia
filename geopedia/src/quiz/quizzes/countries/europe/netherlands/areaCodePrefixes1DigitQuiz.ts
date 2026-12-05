/**
 * Telephone area code quiz for the Netherlands'
 * one-digit geographic area code prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NETHERLANDS_AREA_CODE_PREFIX_1_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${NETHERLANDS_AREA_CODE_PREFIX_1_DIGIT_QUESTIONS.length} one-digit geographic telephone area code prefixes of the Netherlands. ` +
  `Landline numbers contain 10 digits and begin with 0, which is replaced by +31 in international format. ` +
  `Mobile numbers begin with 06 and are not geographically assigned.`;

export const netherlandsAreaCodePrefixes1DigitQuiz: FeatureQuiz = {
  id: "netherlands-area-code-prefixes-1-digit",
  name: "1-Digit Area Code Prefixes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "netherlands-area-code-prefixes-1-digit",

  answerProperty: "area_code",
  answerType: "single",

  questions: NETHERLANDS_AREA_CODE_PREFIX_1_DIGIT_QUESTIONS,
};
