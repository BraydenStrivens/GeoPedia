import type { FeatureQuiz } from "@/types/quiz";

import { NORWAY_PRE_REFORM_MUNICIPALITY_QUESTIONS } from "./data/preReformAdmin";

const description =
  `Learn Norway's ${NORWAY_PRE_REFORM_MUNICIPALITY_QUESTIONS.length} municipalities (kommuner) as they existed from 2020 to 2023. ` +
  `Municipalities with official Sámi or Kven names are shown with the Norwegian name first, e.g. Kautokeino / Guovdageaidnu, as both names commonly appear on signs. ` +
  `Municipalities sharing a name are distinguished the Norwegian way by adding their county, e.g. Herøy i Nordland and Herøy i Møre og Romsdal.`;

export const norwayPreReformMunicipalitiesQuiz: FeatureQuiz = {
  id: "norway-pre-reform-municipalities",
  name: "Kommuner - Municipalities (Pre-Reform)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "norway-pre-reform-municipalities",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "county",
        label: "County",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: NORWAY_PRE_REFORM_MUNICIPALITY_QUESTIONS,
};
