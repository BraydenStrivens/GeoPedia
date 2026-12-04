/**
 * Quiz for France's five traditional geographic telephone zones.
 *
 * The leading national trunk prefix (0) is excluded from
 * the digit count.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FRANCE_AREA_CODE_PREFIX_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${FRANCE_AREA_CODE_PREFIX_QUESTIONS.length} geographic telephone area code prefixes of France. ` +
  `French phone numbers contain 10 digits domestically (0X XX XX XX XX).` +
  `Landline prefixes 01-05 represent traditional geographic regions, while mobile (06-07) and VoIP (09) numbers are non-geographic. `;

export const franceAreaCodePrefixesQuiz: FeatureQuiz = {
  id: "france-area-code-prefixes",
  name: "1-Digit Area Code Prefixes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "france-area-code-prefixes",

  answerProperty: "area_code",
  answerType: "single",

  questions: FRANCE_AREA_CODE_PREFIX_QUESTIONS,
};
