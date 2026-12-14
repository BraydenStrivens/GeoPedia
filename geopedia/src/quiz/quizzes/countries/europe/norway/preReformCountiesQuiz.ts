import type { FeatureQuiz } from "@/types/quiz";

import { NORWAY_PRE_REFORM_COUNTY_QUESTIONS } from "./data/preReformAdmin";

const description =
  `Learn Norway's ${NORWAY_PRE_REFORM_COUNTY_QUESTIONS.length} counties (fylker) as they existed from 2020 to 2023. ` +
  `These boundaries match the majority of Norway's Street View coverage in GeoGuessr, which predates the 2024 county reform.`;

export const norwayPreReformCountiesQuiz: FeatureQuiz = {
  id: "norway-pre-reform-counties",
  name: "Fylker - Counties (Pre-Reform)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "norway-pre-reform-counties",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NORWAY_PRE_REFORM_COUNTY_QUESTIONS,
};
