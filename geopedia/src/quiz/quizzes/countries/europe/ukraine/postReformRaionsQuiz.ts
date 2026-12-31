import type { FeatureQuiz } from "@/types/quiz";

import { UKRAINE_POST_REFORM_RAION_QUESTIONS } from "./data/admin";

const description =
  `Learn Ukraine's ${UKRAINE_POST_REFORM_RAION_QUESTIONS.length} raions (райони) as they have been since the July 2020 reform. ` +
  `Names are given without the word "raion" and romanized with Ukraine's official transliteration (Buchanskyi). ` +
  `Most GeoGuessr coverage of Ukraine was taken before the reform, so the pre-reform raions match what you see on Street View.`;

export const ukrainePostReformRaionsQuiz: FeatureQuiz = {
  id: "ukraine-post-reform-raions",
  name: "Райони - Raions (Post-Reform)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ukraine-post-reform-raions",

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

  questions: UKRAINE_POST_REFORM_RAION_QUESTIONS,
};
