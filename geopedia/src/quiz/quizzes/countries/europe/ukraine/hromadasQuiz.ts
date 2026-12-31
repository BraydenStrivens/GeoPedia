import type { FeatureQuiz } from "@/types/quiz";

import { UKRAINE_HROMADA_QUESTIONS } from "./data/admin";

const description =
  `Learn Ukraine's ${UKRAINE_HROMADA_QUESTIONS.length.toLocaleString()} hromadas (територіальні громади) and the city of Kyiv. ` +
  `Hromadas are a product of the decentralisation reform, which merged over 10,000 village, settlement and city councils ` +
  `into 1,469 hromadas, completed in 2020 together with the new raions. ` +
  `None were formed in Crimea or Sevastopol, and the Chornobyl Exclusion Zone belongs to no hromada, so these areas are left blank.`;

export const ukraineHromadasQuiz: FeatureQuiz = {
  id: "ukraine-hromadas",
  name: "Громади - Hromadas",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ukraine-hromadas",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "oblast",
        label: "Oblast",
        valueType: "string",
      },
      {
        property: "raion",
        label: "Raion",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UKRAINE_HROMADA_QUESTIONS,
};
