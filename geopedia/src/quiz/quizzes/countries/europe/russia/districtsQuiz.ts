import type { FeatureQuiz } from "@/types/quiz";

import { RUSSIA_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn Russia's ${RUSSIA_DISTRICT_QUESTIONS.length.toLocaleString()} districts (районы и округа): ` +
  `the municipal raions, municipal okrugs, urban okrugs and closed cities of the 83 federal subjects, ` +
  `plus Moscow's administrative okrugs and Saint Petersburg's districts. ` +
  `English names use BGN/PCGN romanization, the same system as GeoGuessr's map labels. ` +
  `Crimea is not included.`;

export const russiaDistrictsQuiz: FeatureQuiz = {
  id: "russia-districts",
  name: "Районы и округа - Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "russia-districts",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "federal_district",
        label: "Federal District",
        valueType: "string",
      },
      {
        property: "subject",
        label: "Federal Subject",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: RUSSIA_DISTRICT_QUESTIONS,
};
