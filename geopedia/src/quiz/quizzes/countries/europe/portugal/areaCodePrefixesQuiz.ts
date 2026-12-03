/**
 * Phone code quiz for Portugal's two-digit geographic prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { PORTUGAL_AREA_CODE_PREFIX_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${PORTUGAL_AREA_CODE_PREFIX_QUESTIONS.length} two-digit landline prefixes of Portugal. ` +
  `Phone numbers are 9 digits long, with landlines starting with 2 and mobile numbers starting with 9. ` +
  `Geographic area codes are 2 or 3 digits long.`;

export const portugalAreaCodePrefixesQuiz: FeatureQuiz = {
  id: "portugal-area-code-prefixes",
  name: "2-Digit Phone Code Prefixes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "portugal-area-code-prefixes",

  answerProperty: "area_code",
  answerType: "single",

  questions: PORTUGAL_AREA_CODE_PREFIX_QUESTIONS,
};
