/**
 * Quiz for France's two-digit postal code prefixes.
 *
 * Reuses the department map and supports grouping by region.
 * Both Corsican departments share the postal code prefix 20.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FRANCE_POSTAL_CODE_PREFIX_QUESTIONS } from "./data/postalCodes";

const description =
  `Learn the ${FRANCE_POSTAL_CODE_PREFIX_QUESTIONS.length} two-digit postal code prefixes of metropolitan France. ` +
  `French postal codes contain five digits, with the first two generally corresponding to the department number. `;

export const francePostalCodePrefixesQuiz: FeatureQuiz = {
  id: "france-postal-code-prefixes",
  name: "2-Digit Postal Code Prefixes",
  description,

  quizTopic: "Postal Codes",
  kind: "feature",
  mapId: "france-departments",

  answerProperty: "postal_code_prefix",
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

  questions: FRANCE_POSTAL_CODE_PREFIX_QUESTIONS,
};
