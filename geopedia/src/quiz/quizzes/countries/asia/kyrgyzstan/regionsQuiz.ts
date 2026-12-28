import type { FeatureQuiz } from "@/types/quiz";

import { KYRGYZSTAN_REGION_QUESTIONS } from "./data/admin";

const description =
  `Learn Kyrgyzstan's ${KYRGYZSTAN_REGION_QUESTIONS.length} first-level divisions: ` +
  `its 7 regions (облустар) and the cities of Bishkek and Osh. ` +
  `Native names are in Kyrgyz, and the English names follow the Kyrgyz spelling ` +
  `(Ysyk-Kol rather than Issyk-Kul). `;

export const kyrgyzstanRegionsQuiz: FeatureQuiz = {
  id: "kyrgyzstan-regions",
  name: "Облустар - Regions",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "kyrgyzstan-regions",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: KYRGYZSTAN_REGION_QUESTIONS,
};
