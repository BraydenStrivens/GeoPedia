import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_COUNTY_QUESTIONS } from "./data/admin";

const description =
  `Learn Sweden's ${SWEDEN_COUNTY_QUESTIONS.length} counties (län), the country's regional level of government. ` +
  `County names are given in their official Swedish form, e.g. Stockholms län and Västra Götalands län. `;

export const swedenCountiesQuiz: FeatureQuiz = {
  id: "sweden-counties",
  name: "Län - Counties",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "sweden-counties",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: SWEDEN_COUNTY_QUESTIONS,
};
