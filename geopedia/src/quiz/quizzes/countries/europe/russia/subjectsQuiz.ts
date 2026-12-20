import type { FeatureQuiz } from "@/types/quiz";

import { RUSSIA_SUBJECT_QUESTIONS } from "./data/admin";

const description =
  `Learn Russia's ${RUSSIA_SUBJECT_QUESTIONS.length} federal subjects (субъекты): ` +
  `its oblasts, krais, republics and autonomous okrugs, the Jewish Autonomous Oblast, ` +
  `and the federal cities of Moscow and Saint Petersburg. ` +
  `Crimea and Sevastopol are not included. ` +
  `Use federal district groups to study them in smaller sets.`;

export const russiaSubjectsQuiz: FeatureQuiz = {
  id: "russia-subjects",
  name: "Субъекты - Federal Subjects",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "russia-subjects",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "federal_district",
        label: "Federal District",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: RUSSIA_SUBJECT_QUESTIONS,
};
