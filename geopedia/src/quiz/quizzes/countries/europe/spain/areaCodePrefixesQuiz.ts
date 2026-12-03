/**
 * Quiz for Spain's two-digit geographic telephone area code prefixes.
 *
 * Each question represents a geographic area code prefix,
 * displayed with a trailing hyphen.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_AREA_CODE_PREFIX_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${SPAIN_AREA_CODE_PREFIX_QUESTIONS.length} two-digit geographic area code prefixes of Spain. ` +
  `Spanish phone numbers are 9 digits long, with geographic landline codes beginning with 9 and non-geographic mobile numbers beginning with 6 or 7. ` +
  `Geographic area codes are 2 or 3 digits long.`;

export const spainAreaCodePrefixesQuiz: FeatureQuiz = {
  id: "spain-area-code-prefixes",
  name: "2-Digit Area Code Prefixes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "spain-area-code-prefixes",

  answerProperty: "area_code",
  answerType: "single",

  questions: SPAIN_AREA_CODE_PREFIX_QUESTIONS,
};
