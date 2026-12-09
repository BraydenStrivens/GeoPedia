/**
 * Feature quiz for Ireland's telephone area code prefix regions.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_AREA_CODE_PREFIX_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${IRELAND_AREA_CODE_PREFIX_QUESTIONS.length} geographic telephone ` +
  `area code prefix regions of Ireland. The first digit following the ` +
  `domestic leading 0 identifies a broad geographic region. ` +
  `The boundaries are approximated using telephone observations from ` +
  `OpenStreetMap.`;

export const irelandAreaCodePrefixesQuiz: FeatureQuiz = {
  id: "ireland-area-code-prefixes",
  name: "Area Code Prefixes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "ireland-area-code-prefixes",

  answerProperty: "prefix",
  answerType: "single",

  questions: IRELAND_AREA_CODE_PREFIX_QUESTIONS,
};
