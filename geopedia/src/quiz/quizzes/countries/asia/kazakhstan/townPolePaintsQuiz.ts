/**
 * Defines Kazakhstan's town pole-paints quiz.
 *
 * Each question references a canonical town from Kazakhstan's generated town
 * dataset and uses an image of a locally distinctive pole paint as its prompt.
 * Regional paints are pinned on one town of the region and relabelled with the
 * region's name.
 */

import type { TownQuizConfig } from "@/types/quiz";

import { KAZAKHSTAN_TOWN_POLE_PAINT_QUESTIONS } from "./data/townPolePaints";

const description =
  "Learn the pole paints of 10 Kazakh towns and 3 regions. " +
  "Kyzylorda has two: its poles and its lamp posts. " +
  "Akmola, Atyrau and West Kazakhstan Region paints are used across the whole region, " +
  "so their pins sit on one town of the region and are labelled with the region: " +
  "Atyrau and Oral, the regions' largest towns, and Stepnogorsk for Akmola, " +
  "whose paint covers the region except Kokshetau and Shchuchinsk, which have their own.";

export const kazakhstanTownPolePaintsQuizConfig: TownQuizConfig = {
  id: "kaz-town-pole-paints",
  name: "Kazakhstan Town Pole Paints",
  description,

  questions: KAZAKHSTAN_TOWN_POLE_PAINT_QUESTIONS,
};
