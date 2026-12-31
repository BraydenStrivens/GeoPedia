import type { FeatureQuiz } from "@/types/quiz";

import { UKRAINE_PRE_REFORM_RAION_QUESTIONS } from "./data/preReformAdmin";

const description =
  `Learn Ukraine's ${UKRAINE_PRE_REFORM_RAION_QUESTIONS.length} second-level divisions as they were until the July 2020 reform. ` +
  `Most GeoGuessr coverage of Ukraine was taken before the reform, so these are the divisions you see on Street View. ` +
  `Names shared by several units are told apart by their oblast, e.g. Ivanivskyi (Kherson Oblast). `;

export const ukrainePreReformRaionsQuiz: FeatureQuiz = {
  id: "ukraine-pre-reform-raions",
  name: "Райони - Raions (Pre-Reform)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ukraine-pre-reform-raions",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "oblast",
        label: "Oblast",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UKRAINE_PRE_REFORM_RAION_QUESTIONS,
};
