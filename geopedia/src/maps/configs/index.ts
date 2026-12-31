/**
 * Provides centralized access to GeoPedia's country-specific and global map
 * configurations.
 *
 * Each country's maps are stored in its own folder and exported through that
 * folder's index file. Global maps are stored separately because they are not
 * owned by one individual country.
 *
 * This module combines those exports into registries so application code can
 * retrieve maps by country and map ID, or retrieve maps used by GeoPedia's
 * Global section, without knowing where the underlying configuration files are
 * stored.
 *
 * New countries should be imported and added to `countryMapRegistry` as their
 * maps are added to GeoPedia. New global maps should be exported from the
 * Global map index so they are automatically included in `globalMapRegistry`.
 */

import type { MapConfig } from "@/maps/types";

import * as botswanaMaps from "./countries/africa/botswana";
import * as eswatiniMaps from "./countries/africa/eswatini";
import * as ghanaMaps from "./countries/africa/ghana";
import * as kenyaMaps from "./countries/africa/kenya";
import * as lesothoMaps from "./countries/africa/lesotho";
import * as namibiaMaps from "./countries/africa/namibia";
import * as nigeriaMaps from "./countries/africa/nigeria";
import * as rwandaMaps from "./countries/africa/rwanda";
import * as saoTomeMaps from "./countries/africa/sao_tome_and_principe";
import * as senegalMaps from "./countries/africa/senegal";
import * as southAfricaMaps from "./countries/africa/south-africa";
import * as tunisiaMaps from "./countries/africa/tunisia";
import * as ugandaMaps from "./countries/africa/uganda";
import * as bangladeshMaps from "./countries/asia/bangladesh";
import * as bhutanMaps from "./countries/asia/bhutan";
import * as cambodiaMaps from "./countries/asia/cambodia";
import * as indonesiaMaps from "./countries/asia/indonesia";
import * as japanMaps from "./countries/asia/japan";
import * as kazakhstanMaps from "./countries/asia/kazakhstan";
import * as kyrgyzstanMaps from "./countries/asia/kyrgyzstan";
import * as malaysiaMaps from "./countries/asia/malaysia";
import * as mongoliaMaps from "./countries/asia/mongolia";
import * as nepalMaps from "./countries/asia/nepal";
import * as philippinesMaps from "./countries/asia/philippines";
import * as southKoreaMaps from "./countries/asia/south-korea";
import * as taiwanMaps from "./countries/asia/taiwan";
import * as thailandMaps from "./countries/asia/thailand";
import * as vietnamMaps from "./countries/asia/vietnam";
import * as costaRicaMaps from "./countries/central-america/costa-rica";
import * as dominicanRepublicMaps from "./countries/central-america/dominican-republic";
import * as guatemalaMaps from "./countries/central-america/guatemala";
import * as panamaMaps from "./countries/central-america/panama";
import * as belgiumMaps from "./countries/europe/belgium";
import * as denmarkMaps from "./countries/europe/denmark";
import * as finlandMaps from "./countries/europe/finland";
import * as franceMaps from "./countries/europe/france";
import * as germanyMaps from "./countries/europe/germany";
import * as icelandMaps from "./countries/europe/iceland";
import * as irelandMaps from "./countries/europe/ireland";
import * as netherlandsMaps from "./countries/europe/netherlands";
import * as norwayMaps from "./countries/europe/norway";
import * as portugalMaps from "./countries/europe/portugal";
import * as russiaMaps from "./countries/europe/russia";
import * as spainMaps from "./countries/europe/spain";
import * as swedenMaps from "./countries/europe/sweden";
import * as ukraineMaps from "./countries/europe/ukraine";
import * as unitedKingdomMaps from "./countries/europe/united-kingdom";
import * as canadaMaps from "./countries/north-america/canada";
import * as mexicoMaps from "./countries/north-america/mexico";
import * as puertoRicoMaps from "./countries/north-america/puerto-rico";
import * as usVirginIslandMaps from "./countries/north-america/us-virgin-islands";
import * as usaMaps from "./countries/north-america/usa";
import * as australiaMaps from "./countries/oceania/australia";
import * as newZealandMaps from "./countries/oceania/new-zealand";
import * as argentinaMaps from "./countries/south-america/argentina";
import * as boliviaMaps from "./countries/south-america/bolivia";
import * as brazilMaps from "./countries/south-america/brazil";
import * as chileMaps from "./countries/south-america/chile";
import * as colombiaMaps from "./countries/south-america/colombia";
import * as ecuadorMaps from "./countries/south-america/ecuador";
import * as paraguayMaps from "./countries/south-america/paraguay";
import * as peruMaps from "./countries/south-america/peru";
import * as uruguayMaps from "./countries/south-america/uruguay";
import * as globalMaps from "./global";

/**
 * Maps each country ID to every map configuration registered for that country.
 *
 * Object.values() converts a country's module exports into an array, so newly
 * exported map configurations are automatically included without maintaining
 * a second manual list.
 */
const countryMapRegistry: Record<string, MapConfig[]> = {
  // North America
  usa: Object.values(usaMaps),
  can: Object.values(canadaMaps),
  mex: Object.values(mexicoMaps),
  pri: Object.values(puertoRicoMaps),
  vir: Object.values(usVirginIslandMaps),

  // Central America
  cri: Object.values(costaRicaMaps),
  pan: Object.values(panamaMaps),
  dom: Object.values(dominicanRepublicMaps),
  gtm: Object.values(guatemalaMaps),

  // South America
  col: Object.values(colombiaMaps),
  bra: Object.values(brazilMaps),
  ecu: Object.values(ecuadorMaps),
  per: Object.values(peruMaps),
  bol: Object.values(boliviaMaps),
  pry: Object.values(paraguayMaps),
  ury: Object.values(uruguayMaps),
  arg: Object.values(argentinaMaps),
  chl: Object.values(chileMaps),

  // Africa
  sen: Object.values(senegalMaps),
  tun: Object.values(tunisiaMaps),
  gha: Object.values(ghanaMaps),
  nga: Object.values(nigeriaMaps),
  stp: Object.values(saoTomeMaps),
  ken: Object.values(kenyaMaps),
  uga: Object.values(ugandaMaps),
  rwa: Object.values(rwandaMaps),
  nam: Object.values(namibiaMaps),
  bwa: Object.values(botswanaMaps),
  zaf: Object.values(southAfricaMaps),
  lso: Object.values(lesothoMaps),
  swz: Object.values(eswatiniMaps),

  // Asia
  jpn: Object.values(japanMaps),
  kor: Object.values(southKoreaMaps),
  twn: Object.values(taiwanMaps),
  phl: Object.values(philippinesMaps),
  idn: Object.values(indonesiaMaps),
  mys: Object.values(malaysiaMaps),
  vnm: Object.values(vietnamMaps),
  khm: Object.values(cambodiaMaps),
  tha: Object.values(thailandMaps),
  bgd: Object.values(bangladeshMaps),
  btn: Object.values(bhutanMaps),
  npl: Object.values(nepalMaps),
  kaz: Object.values(kazakhstanMaps),
  mng: Object.values(mongoliaMaps),
  kgz: Object.values(kyrgyzstanMaps),

  // Oceania
  aus: Object.values(australiaMaps),
  nzl: Object.values(newZealandMaps),

  // Europe
  prt: Object.values(portugalMaps),
  esp: Object.values(spainMaps),
  fra: Object.values(franceMaps),
  bel: Object.values(belgiumMaps),
  nld: Object.values(netherlandsMaps),
  gbr: Object.values(unitedKingdomMaps),
  irl: Object.values(irelandMaps),
  isl: Object.values(icelandMaps),
  deu: Object.values(germanyMaps),
  dnk: Object.values(denmarkMaps),
  nor: Object.values(norwayMaps),
  swe: Object.values(swedenMaps),
  fin: Object.values(finlandMaps),
  rus: Object.values(russiaMaps),
  ukr: Object.values(ukraineMaps),
};

/**
 * Stores every map configuration registered for GeoPedia's Global section.
 *
 * Object.values() converts the Global map module exports into an array, so
 * newly exported global map configurations are automatically included without
 * maintaining a second manual list.
 */
const globalMapRegistry: MapConfig[] = Object.values(globalMaps);

/**
 * Returns every map configuration registered for a country.
 *
 * Country IDs are normalized to lowercase because routing or external
 * geographic data may provide IDs using different capitalization.
 *
 * @param countryId - Country whose map configurations should be retrieved.
 * @returns All maps registered for the country, or an empty array when the
 * country is not registered.
 */
export function getCountryMaps(countryId: string): MapConfig[] {
  const normalizedCountryId = countryId.toLowerCase();

  return countryMapRegistry[normalizedCountryId] ?? [];
}

/**
 * Finds a specific map configuration registered for a country.
 *
 * @param countryId - Country containing the requested map.
 * @param mapId - Unique identifier of the map configuration to retrieve.
 * @returns The matching map configuration, or `undefined` when either the
 * country or map is not registered.
 */
export function getCountryMap(
  countryId: string,
  mapId: string,
): MapConfig | undefined {
  return getCountryMaps(countryId).find(
    (mapConfig) => mapConfig.id === mapId,
  );
}

/**
 * Returns every map configuration registered for GeoPedia's Global section.
 *
 * @returns All registered global map configurations.
 */
export function getGlobalMaps(): MapConfig[] {
  return globalMapRegistry;
}

/**
 * Finds a specific map configuration registered for GeoPedia's Global section.
 *
 * @param mapId - Unique identifier of the global map configuration to retrieve.
 * @returns The matching global map configuration, or `undefined` when the map
 * is not registered.
 */
export function getGlobalMap(mapId: string): MapConfig | undefined {
  return globalMapRegistry.find(
    (mapConfig) => mapConfig.id === mapId,
  );
}
