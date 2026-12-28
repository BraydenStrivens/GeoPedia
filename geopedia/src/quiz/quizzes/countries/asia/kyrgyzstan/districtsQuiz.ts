import type { FeatureQuiz } from "@/types/quiz";

import { KYRGYZSTAN_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn Kyrgyzstan's ${KYRGYZSTAN_DISTRICT_QUESTIONS.length} districts (райондор): ` +
  `the rural districts and cities of regional significance of the 7 regions, ` +
  `plus the 4 districts of Bishkek and the city of Osh. ` +
  `A city and a district sharing a name are marked "(City)" and "(District)". ` +
  `Manas (City) was called Jalal-Abad until 2025, and older Street View still shows that name. `;

export const kyrgyzstanDistrictsQuiz: FeatureQuiz = {
  id: "kyrgyzstan-districts",
  name: "Райондор - Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "kyrgyzstan-districts",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: KYRGYZSTAN_DISTRICT_QUESTIONS,
};
