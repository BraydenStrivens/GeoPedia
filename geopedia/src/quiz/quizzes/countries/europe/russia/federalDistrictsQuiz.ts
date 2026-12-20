import type { FeatureQuiz } from "@/types/quiz";

import { RUSSIA_FEDERAL_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn Russia's ${RUSSIA_FEDERAL_DISTRICT_QUESTIONS.length} federal districts (федеральные округа), ` +
  `the groups the federal subjects are organised into. ` +
  `Crimea and Sevastopol are not included.`;

export const russiaFederalDistrictsQuiz: FeatureQuiz = {
  id: "russia-federal-districts",
  name: "Федеральные округа - Federal Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "russia-federal-districts",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: RUSSIA_FEDERAL_DISTRICT_QUESTIONS,
};
