import type { FeatureQuiz } from "@/types/quiz";

import { MONGOLIA_PROVINCE_QUESTIONS } from "./data/admin";

const description =
  `Learn Mongolia's ${MONGOLIA_PROVINCE_QUESTIONS.length} first-level divisions: ` +
  `its 21 provinces (аймгууд) and the capital, Ulaanbaatar. ` +
  `Native names are in Mongolian Cyrillic, the script on road signs. `;

export const mongoliaProvincesQuiz: FeatureQuiz = {
  id: "mongolia-provinces",
  name: "Аймгууд - Provinces",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "mongolia-provinces",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: MONGOLIA_PROVINCE_QUESTIONS,
};
