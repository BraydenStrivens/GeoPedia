/**
 * Telephone area code quiz for Belgium's one-digit
 * geographic area code prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { BELGIUM_AREA_CODE_PREFIX_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${BELGIUM_AREA_CODE_PREFIX_QUESTIONS.length} one-digit geographic telephone area code prefixes of Belgium. ` +
  `Landline numbers contain 9 digits and begin with 0. ` +
  `Mobile numbers contain 10 digits, begin with 045-049, and are not geographically assigned. `;

export const belgiumAreaCodePrefixesQuiz: FeatureQuiz = {
  id: "belgium-area-code-prefixes",
  name: "1-Digit Area Code Prefixes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "belgium-area-code-prefixes",

  answerProperty: "area_code",
  answerType: "single",

  questions: BELGIUM_AREA_CODE_PREFIX_QUESTIONS,
};
