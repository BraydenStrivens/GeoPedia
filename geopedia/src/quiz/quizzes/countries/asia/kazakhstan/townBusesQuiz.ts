/**
 * Defines Kazakhstan's town buses quiz.
 *
 * Each question references a canonical town from Kazakhstan's generated town
 * dataset and uses an image of the town's distinctive city bus as its prompt.
 */

import type { TownQuizConfig } from "@/types/quiz";

import { KAZAKHSTAN_TOWN_BUS_QUESTIONS } from "./data/townBuses";

const description =
  "Learn to identify 6 Kazakh cities by their distinctive city buses, " +
  "from Astana's white and green electric buses to Aktobe's orange ones.";

export const kazakhstanTownBusesQuizConfig: TownQuizConfig = {
  id: "kaz-town-buses",
  name: "Kazakhstan Town Buses",
  description,

  questions: KAZAKHSTAN_TOWN_BUS_QUESTIONS,
};
