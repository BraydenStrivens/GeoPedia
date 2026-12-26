import type { FeatureQuiz } from "@/types/quiz";

import { MONGOLIA_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn Mongolia's ${MONGOLIA_DISTRICT_QUESTIONS.length} districts: ` +
  `the sums (сумд) of the 21 provinces, plus the 9 districts (дүүргүүд) of Ulaanbaatar. ` +
  `Many sum names repeat across provinces, so repeated names carry their province, ` +
  `e.g. "Bulgan (Arkhangai)". `;

export const mongoliaDistrictsQuiz: FeatureQuiz = {
  id: "mongolia-districts",
  name: "Сумд - Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "mongolia-districts",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "province",
        label: "Province",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: MONGOLIA_DISTRICT_QUESTIONS,
};
