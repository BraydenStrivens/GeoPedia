import type { FeatureQuiz } from "@/types/quiz";

import { FINLAND_MUNICIPALITY_QUESTIONS } from "./data/admin";

const description =
  `Learn Finland's ${FINLAND_MUNICIPALITY_QUESTIONS.length} municipalities (kunnat). ` +
  `Names follow each municipality's official languages: Finnish-speaking municipalities use their Finnish name, ` +
  `bilingual ones give both names with the majority language first (Finnish / Swedish), ` +
  `and the Swedish-speaking Åland municipalities use their Swedish name. ` +
  `The four Sámi-speaking municipalities of Lapland add their Northern Sámi name, e.g. Inari / Anár and Utsjoki / Ohcejohka. ` +
  `Useful for GeoGuessr, where bilingual road signs point to Finland's Swedish-speaking coast.`;

export const finlandMunicipalitiesQuiz: FeatureQuiz = {
  id: "finland-municipalities",
  name: "Kunnat - Municipalities",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "finland-municipalities",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "region",
        label: "Region",
        valueType: "string",
      },
      {
        property: "sub_region",
        label: "Sub-region",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: FINLAND_MUNICIPALITY_QUESTIONS,
};
