export type AbilityClass = "recon" | "trap" | "suppress" | "other";

const classes: Record<string, AbilityClass> = {
  "recon-bolt": "recon",
  "owl-drone": "recon",
  haunt: "recon",
  prowler: "recon",
  "stealth-drone": "recon",
  spycam: "recon",
  alarmbot: "trap",
  turret: "trap",
  trapwire: "trap",
  nanoswarm: "trap",
  razorvine: "trap",
  gravnet: "trap",
  "zero-point": "suppress",
  "arc-rose": "suppress",
};

export function abilityClass(ability: string | undefined): AbilityClass {
  return ability ? classes[ability.toLocaleLowerCase()] ?? "other" : "other";
}