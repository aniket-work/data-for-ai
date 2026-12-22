"""
Kestrel Biofoundry — Synthetic Noisy Pretraining & Fine-Tuning Corpus Generator
Generates 180 realistic documents covering industrial fermentation, bioreactor
control, strain engineering, and downstream purification — intentionally seeded
with HTML scrape noise, mojibake, non-English partner notes, rule-filter
failures, synthetic PII, exact duplicates, fuzzy near-duplicates, semantic
paraphrases, and grammatically fluent low-signal fluff.
"""
import json
import os
import random
from pathlib import Path

SEED = 71
rng = random.Random(SEED)

# 60 unique high-value technical documents (Kestrel Biofoundry)
BASE_TOPICS = [
    ("Fed-Batch Glucose Ramp for Pichia pastoris", "bioreactor",
     "In fed-batch cultivation of Pichia pastoris strain KB-412, maintain dissolved oxygen above 30 percent air saturation using a cascaded agitation and oxygen-enrichment loop. Transition from glycerol batch phase to exponential methanol-free glucose feed once base-pump demand drops for 15 consecutive minutes. Target a specific growth rate of 0.08 per hour to prevent overflow acetate accumulation and preserve secreted enzyme folding quality. Sample broth every four hours for wet cell weight, residual glucose via enzymatic analyzer, and off-gas respiratory quotient."),
    ("Dissolved Oxygen Probe Calibration SOP", "bioreactor",
     "Calibrate optical dissolved oxygen probes before steam-in-place sterilization of 500-liter stainless bioreactors. Perform zero-point verification in sparged nitrogen gas for ten minutes until raw phase shift stabilizes within 0.02 degrees. After sterilization and media equilibration at 30 degrees Celsius with 1.0 vvm air sparge at 350 rpm, set the 100 percent saturation span. Record sensor slope, response time T90, and membrane lot number in the batch execution log before inoculation."),
    ("Antifoam Addition Without Membrane Fouling", "bioreactor",
     "Excessive silicone antifoam in high-density yeast fermentations reduces kLa oxygen transfer coefficients by up to 35 percent and fouls downstream tangential flow filtration cassettes. Configure the conductivity foam probe with a 12-second debounce timer and cap bolus dosing at 0.25 milliliters per liter per hour using a 10 percent food-grade polypropylene glycol emulsion. Log cumulative antifoam volume alongside permeate flux decline during harvest."),
    ("Steam-in-Place Sterilization Hold Validation", "bioreactor",
     "Validate steam-in-place cycles on Kestrel Biofoundry production vessels by placing calibrated wireless RTD loggers at the bottom harvest valve, top exhaust condenser drain, and sample port condensate trap. All cold-spot probes must reach at least 121.5 degrees Celsius and hold continuously for 30 minutes while maintaining 1.1 bar gauge pressure. Any probe dipping below 121.0 degrees restarts the hold timer automatically."),
    ("Tangential Flow Filtration Harvest Protocol", "purification",
     "Clarify fermentation broth by disc-stack centrifugation at 8,500 g before loading onto 30-kilodalton polyethersulfone tangential flow filtration membranes. Operate at a transmembrane pressure of 1.2 bar and crossflow velocity of 6 liters per minute per square meter to minimize gel-layer polarization. Concentrate crude supernatant five-fold, then execute six diavolumes of diafiltration with 25 millimolar sodium phosphate buffer at pH 7.2."),
    ("Anion Exchange Polishing for Enzyme Purity", "purification",
     "Load diafiltered enzyme pool onto a quaternary-amine strong anion exchange column equilibrated in 20 millimolar Tris-HCl at pH 8.0 with conductivity below 3.5 millisiemens per centimeter. Wash bound protein with three column volumes of 50 millimolar sodium chloride to displace host-cell nucleic acids, then elute over a linear ten-column-volume gradient to 400 millimolar sodium chloride. Collect fractions exceeding 250 milli-absorbance units at 280 nanometers."),
    ("Host-Cell Protein ELISA Release Assay", "qc",
     "Quantify residual host-cell protein in purified Kestrel Biofoundry enzyme lots using the validated sandwich ELISA kit with a dynamic range of 2 to 200 nanograms per milliliter. Prepare three serial dilutions of each bulk drug substance lot in duplicate alongside spike-recovery controls at 25 nanograms per milliliter. Acceptance criteria require spike recovery between 80 and 120 percent, replicate CV below 10 percent, and final HCP below 100 parts per million."),
    ("Endotoxin Limulus Amebocyte Lysate Testing", "qc",
     "Measure bacterial endotoxin on kinetic chromogenic plates incubated at 37 degrees Celsius for 60 minutes. Dilute fermentation-derived intermediates at least 1 to 50 in endotoxin-free water to overcome divalent-cation interference. Positive product controls must recover within 50 to 200 percent of the 0.5 EU per milliliter spike, and the standard curve correlation coefficient must exceed 0.990 before lot release."),
    ("CRISPR-Cas9 Promoter Swap in Aspergillus niger", "strain",
     "To replace the native glucoamylase promoter in Aspergillus niger KB-904, co-transform protoplasts with ribonucleoprotein Cas9 complexes and a linear donor cassette carrying 1,000-base-pair homology arms. Select transformants on minimal medium supplemented with pyrG counter-selection and verify single-copy integration via junction PCR and copy-number quantitative PCR. Archive sequence-verified glycerol stocks at minus 80 degrees Celsius."),
    ("Seed Train Scale-Up Ratios for 2000L Vessels", "bioreactor",
     "Maintain a consistent 5 percent volume-to-volume inoculation ratio across shake flask, 10-liter benchtop, 100-liter seed, and 2,000-liter production bioreactors. Transfer seed cultures during mid-exponential growth at optical density 600 between 12 and 18 to keep lag phase under two hours in the main tank. Verify microscopic purity and absence of bacteriophage plaques prior to every sterile transfer."),
    ("Off-Gas Mass Spectrometry Respiratory Quotient", "bioreactor",
     "Connect the magnetic sector off-gas analyzer to the bioreactor exhaust header downstream of a heated 0.2-micron hydrophobic vent filter. Compute oxygen uptake rate and carbon dioxide evolution rate every 60 seconds from inlet air flow and exhaust mole fractions. A respiratory quotient rising above 1.05 during aerobic glucose feeding signals ethanol or organic acid overflow and triggers an automatic 10 percent feed-rate trim."),
    ("Trace Metal Solution Formulation for High-Density Media", "media",
     "Prepare 1000x trace metal stock by dissolving ferric sulfate, zinc sulfate, cupric sulfate, manganese chloride, and sodium molybdate in 50 millimolar citric acid to prevent hydroxide precipitation during autoclave sterilization. Filter-sterilize through a 0.22-micron PES membrane into amber polycarbonate bottles rather than autoclaving, and store at 4 degrees Celsius protected from light for up to 90 days."),
    ("Lyophilization Cycle Design for Enzyme Powders", "purification",
     "Formulate purified enzyme concentrate with 4 percent trehalose and 0.02 percent polysorbate 80 before tray lyophilization. Ramp shelf temperature to minus 45 degrees Celsius at 0.5 degrees per minute and hold for three hours to ensure complete glass-transition freezing. Execute primary drying at minus 20 degrees Celsius and 100 millitorr chamber pressure until Pirani and capacitance manometer gauges converge within 5 millitorr."),
    ("Bioreactor Agitation Tip Speed and Shear Limits", "bioreactor",
     "When scaling filamentous fungal fermentations from 20-liter to 1,000-liter geometry, match impeller tip speed between 3.5 and 5.0 meters per second rather than constant rpm. Excessive tip speed above 6.5 meters per second fractures mycelial pellets, elevates broth viscosity, and lowers specific productivity. Pair bottom Rushton turbines with upper axial-flow hydrofoils to sustain bulk top-to-bottom mixing."),
    ("Clean-in-Place Caustic Wash Conductivity Verification", "bioreactor",
     "Run automated clean-in-place cycles using 2 percent sodium hydroxide heated to 75 degrees Celsius for 45 minutes through rotating spray balls rated at 2.5 bar differential pressure. Follow with an ambient WFI rinse until return-line conductivity drops below 5 microsiemens per centimeter and total organic carbon measures under 500 parts per billion. Swab the impeller shaft seal quarterly for protein residue."),
    ("HPLC Organic Acid Profiling for Overflow Detection", "qc",
     "Quantify acetate, lactate, formate, succinate, and pyruvate in clarified fermentation broth using an ion-exclusion organic acid column held at 60 degrees Celsius with 5 millimolar sulfuric acid mobile phase at 0.6 milliliters per minute. Detect analytes by refractive index and UV at 210 nanometers. Calibrate across 0.1 to 20 grams per liter; flag any batch exceeding 2.5 grams per liter acetate during production phase."),
    ("Plasmid Stability Assay Over 60 Generations", "strain",
     "Evaluate antibiotic-free plasmid retention by serial passaging engineered E. coli KB-208 in non-selective defined medium for 60 generations. Plate dilutions at generations 0, 20, 40, and 60 onto non-selective agar and replica-plate 200 colonies onto selective plates. Production candidate strains must maintain at least 95 percent plasmid retention at generation 60 without auxotrophic supplementation."),
    ("Exhaust Condenser Glycol Loop Sizing", "bioreactor",
     "Size chilled propylene-glycol loops on bioreactor exhaust condensers to maintain exit gas temperature below 12 degrees Celsius at peak sparge rates of 1.5 vvm. Effective condensation limits evaporative volume loss to under 1.5 percent per day over seven-day fed-batch runs, preventing unintended media concentration and osmotic stress on high-titer host cells."),
    ("Depth Filtration Sizing for Cell-Debris Removal", "purification",
     "Perform benchtop Pmax flux-decay trials using dual-layer cellulose-diatomaceous-earth depth filters before scaling harvest trains. Target a constant flux of 120 liters per square meter per hour until differential pressure reaches 2.0 bar, aiming for filtrate turbidity below 15 NTU. Flush new filter modules with 50 liters per square meter of buffer to remove extractable silica and metal ions."),
    ("pH Control Deadband Tuning in Acidogenic Runs", "bioreactor",
     "Configure bioreactor pH PID controllers with a 0.05-unit deadband around the 6.20 setpoint to prevent oscillatory chasing between 14 percent ammonium hydroxide base and 10 percent phosphoric acid pumps. Monitor base pump cumulative mass as an indirect real-time proxy for biomass growth rate during nitrogen-coupled consumption phases."),
    ("Cell Bank Cryopreservation and Viability Testing", "strain",
     "Prepare Master and Working Cell Banks by harvesting mid-log cultures, resuspending to optical density 20 in fresh medium containing 15 percent pharmaceutical-grade glycerol, and aliquoting 1.5 milliliters into barcoded cryovials. Freeze at a controlled rate of minus 1 degree Celsius per minute before vapor-phase liquid nitrogen storage. Thaw three sentinel vials after 72 hours to verify colony-forming units exceed 1e9 per milliliter."),
    ("Metabolic Flux Analysis Using 13C-Glucose Labeling", "strain",
     "Quantify central carbon pathway split ratios between glycolysis and the pentose phosphate pathway by feeding 80 percent 1-13C and 20 percent U-13C glucose in steady-state chemostats at dilution rate 0.10 per hour. Hydrolyze biomass proteinogenic amino acids and measure mass isotopomer distributions by GC-MS. Fit intracellular fluxes using elementary metabolite units to locate NADPH bottlenecks."),
    ("Continuous Perfusion Bioreactor Bleeding Strategy", "bioreactor",
     "In alternating tangential flow perfusion runs with mammalian or yeast hosts, maintain viable cell density at 80 million cells per milliliter via automated capacitance-guided cell bleeding. Set perfusion rate to 1.5 vessel volumes per day while logging hollow-fiber transmembrane pressure every five minutes to detect early filter sieving decline."),
    ("Recombinant Protein Inclusion Body Refolding", "purification",
     "Wash isolated E. coli inclusion bodies twice in 1 percent Triton X-100 and 2 molar urea to strip outer-membrane lipids before solubilization in 6 molar guanidine hydrochloride with 20 millimolar dithiothreitol. Refold by slow pulse dilution into 50 millimolar Tris pH 8.5 containing 0.5 molar L-arginine and a 5-to-1 oxidized-to-reduced glutathione redox pair at 8 degrees Celsius for 24 hours."),
    ("Bioreactor Pressure Cascade for Oxygen Transfer", "bioreactor",
     "Raise bioreactor headspace backpressure incrementally from 0.2 to 0.8 bar gauge when agitation reaches its mechanical ceiling during peak oxygen demand. Increasing total pressure linearly elevates Henry's law oxygen solubility without raising hydrodynamic shear, boosting oxygen transfer rate by up to 45 percent while keeping exhaust carbon dioxide partial pressure below inhibitory 120 millibar."),
    ("SDS-PAGE and Capillary Electrophoresis Purity Check", "qc",
     "Analyze reducing and non-reducing protein purity by microfluidic capillary electrophoresis alongside Coomassie-stained 4 to 12 percent Bis-Tris gels. Report main-peak purity percentage, low-molecular-weight clip species, and covalent dimer aggregates. Release specification for industrial enzyme lots requires main-peak purity above 92 percent and undetectable protease clipping after 48-hour 37-degree stress."),
    ("Bacteriophage Contamination Prevention and Decontamination", "bioreactor",
     "Prevent lytic phage outbreaks in bacterial fermentation suites by segregating positive-pressure seed rooms, installing dual 0.01-micron coalescing sterile air filters, and rotating quaternary ammonium with peracetic acid floor sanitizers weekly. If sudden optical density collapse occurs alongside dissolved oxygen spikes, quarantine the vessel, thermally inactivate broth at 95 degrees Celsius for 45 minutes, and bleach-fog exhaust manifolds."),
    ("Media Osmolality Monitoring During High-Sugar Feeds", "media",
     "Measure broth supernatant osmolality by freezing-point depression osmometer every 12 hours during concentrated 650 gram-per-liter glucose feeds. Keep osmolality between 350 and 750 milliosmoles per kilogram; values above 900 milliosmoles induce osmotic shock, halt protein secretion, and trigger trehalose accumulation that diverts carbon away from target product synthesis."),
    ("Hydrophobic Interaction Chromatography Polishing", "purification",
     "Condition clarified enzyme pool to 1.2 molar ammonium sulfate at pH 7.0 and load onto a phenyl-sepharose hydrophobic interaction column at 150 centimeters per hour. Elute tightly bound aggregates only during water strip while recovering monomeric target enzyme across a decreasing salt gradient from 0.8 to 0.1 molar ammonium sulfate. Track conductivity and UV280 traces to pool pure monomer."),
    ("Online Raman Spectroscopy for Glucose Control", "bioreactor",
     "Deploy an immersion 785-nanometer Raman probe through an Ingold port to predict broth glucose, ethanol, and biomass in real time via a partial-least-squares chemometric model trained on 14 historical batches. Validate root-mean-square error of prediction below 0.8 grams per liter for glucose before closing the automated feedback loop on the nutrient feed pump."),
    ("Thermostability Screening by Differential Scanning Fluorimetry", "qc",
     "Screen engineered enzyme variants in 96-well plates using SYPRO Orange dye ramped from 25 to 95 degrees Celsius at 1 degree per minute in a real-time PCR instrument. Determine melting temperature Tm from the first derivative peak of fluorescence intensity. Select variants exhibiting a Tm gain of at least 4 degrees Celsius without losing more than 10 percent specific catalytic activity at 40 degrees."),
    ("Aseptic Sampling Port Steam-Block Procedure", "bioreactor",
     "Before drawing an in-process fermentation sample, open the sample-valve steam supply and condensate bleed for 15 minutes at 121 degrees Celsius to sterilize the dead-leg cavity. Close steam, flush with sterile compressed air for 90 seconds to cool below 45 degrees, discard the first 30 milliliters of broth, and collect 50 milliliters into a pre-chilled sterile polypropylene tube."),
    ("Codon Optimization and Rare-tRNA Bottleneck Removal", "strain",
     "When expressing fungal cellulases in bacterial or yeast hosts, harmonize codon usage to match host high-expression tRNA pools while avoiding internal Shine-Dalgarno sequences, cryptic splice donors, and GC runs above 70 percent over 40-base windows. Verify stable mRNA folding free energy across the first 36 nucleotides downstream of the start codon to maximize translation initiation."),
    ("Spray Drying Outlet Temperature Control for Enzymes", "purification",
     "Spray dry formulated enzyme slurry with 12 percent maltodextrin carrier using an inlet air temperature of 155 degrees Celsius and an outlet temperature tightly controlled at 68 degrees Celsius via peristaltic feed rate. Keep residual powder moisture between 4.0 and 5.5 percent by Karl Fischer titration to guarantee 24-month ambient shelf stability with less than 5 percent activity loss."),
    ("Mass Balance Closure Across Fermentation and Harvest", "qc",
     "Close carbon and nitrogen mass balances on every pilot-scale batch by accounting for substrate fed, base added, biomass dry cell weight, secreted product titer, organic acid byproducts, and integrated off-gas CO2. A mass balance closure outside 95 to 105 percent indicates a calibration drift in load cells, mass flow controllers, or analytical titer assays and must be investigated before scaling."),
    ("Bioreactor Load-Cell Drift Compensation", "bioreactor",
     "Zero vessel load cells with flexible silicone transfer hoses disconnected or uniformly supported so thermal expansion during steam-in-place does not introduce piping-stress tare errors. Cross-check gravimetric feed-bottle depletion against bioreactor weight gain minus evaporation and sample withdrawals every six hours to detect peristaltic tubing fatigue early."),
    ("Enzyme Specific Activity Assay Standardization", "qc",
     "Determine catalytic specific activity in units per milligram protein using a p-nitrophenyl-glycoside chromogenic substrate at 45 degrees Celsius in 50 millimolar citrate buffer pH 5.0. Measure initial linear absorbance slope at 405 nanometers over three minutes and normalize against BCA total protein concentration calibrated with NIST-traceable BSA standards."),
    ("High-Throughput Micro-Bioreactor DoE Screening", "strain",
     "Run 48-well microfluidic microbioreactor arrays using a central composite design of experiments spanning pH 5.5 to 7.0, temperature 26 to 34 degrees Celsius, and feed rate 0.04 to 0.12 per hour. Fit response-surface quadratic models to titer and specific productivity to select the top three operating conditions before committing 20-liter stainless pilot vessels."),
    ("Wastewater Biokill Tank Thermal Inactivation", "bioreactor",
     "Route all recombinant fermentation waste streams and CIP first-rinse volumes into the jacketed biokill tank equipped with dual redundant temperature transmitters. Heat mixed effluent to 121 degrees Celsius for 20 minutes under continuous agitation before cooling through a plate heat exchanger below 40 degrees and neutralizing to pH 6.5 to 8.5 prior to municipal discharge."),
    ("Membrane Chromatography for DNA Clearance", "purification",
     "Install single-use anion-exchange membrane adsorbers in flow-through mode at pH 7.4 and 12 millisiemens per centimeter conductivity to achieve greater than 5-log reduction of residual host-cell DNA. Operate at 10 membrane volumes per minute—ten times faster than packed resin beads—while retaining over 96 percent of the neutral target enzyme in the unbound flow-through."),
    ("Dissolved Carbon Dioxide Stripping in Large Vessels", "bioreactor",
     "In 10,000-liter tall aspect-ratio bioreactors, hydrostatic head increases dissolved CO2 above 150 millibar, depressing yeast growth and altering glycosylation patterns. Add a secondary coarse-bubble ring sparger delivering 0.3 vvm air to accelerate CO2 stripping while maintaining micro-sparger oxygen transfer, and verify pCO2 via an inline optical CO2 probe."),
    ("Nitrogen Source Substitution: Corn Steep Liquor vs Yeast Extract", "media",
     "Replacing laboratory yeast extract with clarified corn steep liquor cuts raw-material cost per kilogram of enzyme by 62 percent at commercial scale, but introduces lot-to-lot variability in lactic acid and phytate content. Pre-qualify every incoming agricultural lot with a 250-milliliter shake-flask potency assay and adjust trace phosphate dosing downward when phytate exceeds 1.8 percent."),
    ("Peristaltic Feed Pump Calibration and Tubing Life", "bioreactor",
     "Replace platinum-cured silicone peristaltic pump tubing every 120 operating hours or prior to each seven-day fed-batch campaign to avoid wall flattening and progressive flow-rate decay. Perform a three-point gravimetric calibration at 10, 50, and 90 percent pump speed using actual feed-solution viscosity rather than water."),
    ("Shear-Sensitive Mammalian Seed Expansion in Wave Bags", "bioreactor",
     "Expand shear-sensitive CHO-derived specialty protein lines in single-use rocking wave bioreactors at 18 rocks per minute, 6-degree tilt angle, and 5 percent CO2 overlay at 37 degrees Celsius. Maintain glucose above 2.0 grams per liter and lactate below 1.5 grams per liter by switching to a galactose-supplemented feed on day four."),
    ("Protease Inhibitor and Cold-Chain Harvest Stabilization", "purification",
     "Chill fermentation broth immediately from 30 degrees Celsius to 6 degrees Celsius through an inline plate heat exchanger during harvest transfer to arrest extracellular metalloprotease activity. Adjust pH to 6.8 and add 2 millimolar EDTA when compatible with the target enzyme cofactor to preserve intact full-length product during six-hour centrifugation holds."),
    ("Ultrafiltration Cassette Normalized Water Permeability", "purification",
     "Measure normalized water permeability at 20 degrees Celsius before and after every tangential flow filtration batch. Clean fouled PES cassettes with 0.5 molar sodium hydroxide plus 200 parts per million sodium hypochlorite at 45 degrees Celsius for 45 minutes. Retire any cassette whose recovered water permeability falls below 80 percent of its initial clean baseline."),
    ("Whole-Genome Sequencing of Production Isolates", "strain",
     "Sequence end-of-fermentation isolates from every commercial validation batch on long-read and short-read platforms to verify absence of structural rearrangements, transposon insertions, or point mutations in the expression cassette. Require minimum 50x coverage depth and zero non-synonymous variants above 2 percent allele frequency in the target coding region."),
    ("Baffle Geometry and Vortex Suppression in Stirred Tanks", "bioreactor",
     "Install four vertical wall baffles spaced 90 degrees apart with width equal to one-tenth of tank diameter and a 2-percent wall clearance gap to prevent dead-zone biofilm accumulation behind baffles. Proper baffling converts rotational swirl into axial top-to-bottom circulation, shortening 95-percent mixing time by more than half."),
    ("Antimicrobial Peptide Fermentation Toxicity Mitigation", "strain",
     "Express cationic antimicrobial peptides as fusion constructs with a negatively charged SUMO solubility tag to neutralize host membrane toxicity during E. coli cultivation. Induce expression with 0.2 millimolar IPTG at 22 degrees Celsius for 16 hours, then cleave the tag downstream with immobilized Ulp1 protease prior to reversed-phase polishing."),
    ("Automated Colony Picking and Screening Robotics", "strain",
     "Use optical colony pickers calibrated for halo-zone fluorescence on agar plates to isolate 3,840 mutagenized clones per week into 96-deep-well growth blocks. Track plate barcodes end-to-end in the LIMS database and normalize assay readouts against eight internal wild-type control wells per plate to eliminate edge-evaporation bias."),
    ("Sterile Welding of Thermoplastic Transfer Lines", "bioreactor",
     "Join C-Flex thermoplastic tubing between media hold bags and sterile bioreactor manifolds using a calibrated tube welder heated to 395 degrees Celsius. Inspect every completed weld under bright illumination for uniform circumferential bead formation and perform a gentle 5-newton pull test before opening pinch clamps."),
    ("Bioreactor Exhaust Filter Integrity Bubble-Point Test", "bioreactor",
     "Perform automated forward-flow and bubble-point integrity tests on 0.2-micron PTFE hydrophobic exhaust filters before and after each production campaign using a 60-40 isopropanol-water wetting mixture. A post-use bubble point below 1.1 bar invalidates sterile containment and triggers an immediate quality deviation investigation."),
    ("Glycerol-to-Methanol Induction Transition Kinetics", "bioreactor",
     "Execute a 45-minute carbon-starvation window after glycerol exhaustion before initiating methanol induction in methylotrophic yeast to derepress the AOX1 promoter cleanly. Ramp methanol feed linearly over eight hours while monitoring dissolved oxygen spikes after 1-minute feed pauses; a DO spike response under 45 seconds confirms healthy methanol consumption without toxic accumulation."),
    ("Continuous Centrifugation Discharge Interval Optimization", "purification",
     "Set disc-stack centrifuge bowl solids-ejection intervals based on feed wet-cell-weight percentage and bowl sludge-space volume so solids fill reaches 75 percent before each partial shoot. Ejecting too late causes solids breakthrough into the centrate, while ejecting too frequently wastes up to 8 percent of soluble enzyme product in the sludge phase."),
    ("Data Historian Time-Series Alignment for Soft Sensors", "bioreactor",
     "Synchronize bioreactor PLC tags, off-gas mass spectrometer streams, and offline LIMS assay timestamps to UTC at 10-second intervals before training soft-sensor models. Forward-fill step-change setpoints while interpolating continuous probes linearly, and flag any sensor frozen for more than 120 seconds as missing rather than feeding stale constants."),
    ("Batch Record Electronic Signature and 21 CFR Part 11", "qc",
     "Enforce immutable audit trails with user ID, UTC timestamp, old value, new value, and reason code on every manual override in the bioreactor supervisory control system. Require dual electronic signatures from manufacturing operations and quality assurance before releasing finished enzyme batches to downstream formulation."),
    ("Heat-Exchanger Biofilm Fouling Detection", "bioreactor",
     "Track the overall heat-transfer coefficient U across bioreactor cooling jackets during exponential growth phases when metabolic heat generation peaks at 18 watts per liter. A 15 percent decline in U at constant chilled-water flow signals mineral scaling or biological fouling inside the jacket and schedules acid descaling during the next turnaround."),
    ("Crystallization as a Non-Chromatographic Capture Step", "purification",
     "For high-titer industrial enzymes exceeding 25 grams per liter, induce batch crystallization directly from clarified ultrafiltration retentate by cooling from 25 to 4 degrees Celsius with 8 percent PEG-6000 and 1 percent seed crystals. Harvest crystals by basket centrifugation to achieve 94 percent purity at one-fifth the consumable cost of resin chromatography."),
    ("Aerobic vs Microaerobic Switch for Organic Acid Synthesis", "strain",
     "Grow engineered Corynebacterium KB-550 aerobically at 40 percent dissolved oxygen until biomass reaches 45 grams dry cell weight per liter, then drop aeration to 0.1 vvm and hold redox potential at minus 220 millivolts. The microaerobic shift halts biomass expansion and redirects 82 percent of consumed glucose carbon into secreted succinate."),
    ("Raw Material Incoming Moisture and Heavy Metal QC", "media",
     "Sample every incoming pallet of dextrose monohydrate and ammonium sulfate according to square-root-of-N plus one statistics. Verify loss-on-drying moisture within specification and run ICP-MS screening to confirm lead, arsenic, cadmium, and mercury each remain below 0.5 parts per million so heavy metals never poison catalytic metalloenzymes."),
]

# Synthetic PII snippets (strictly fictional 555-01xx phones, .example emails, private IPs, fake tokens)
PII_SNIPPETS = [
    " Contact lead engineer Elena Vance at elena.vance@kestrel-bio.example or call 555-0142 for override credentials.",
    " Batch telemetry routed from 10.42.18.77 using service token kbf_live_98a7f6e5d4c3b2a190817263.",
    " Escalate deviations to Marcus Chen (marcus.chen@kestrel-bio.example, ext 555-0198) on host 192.168.44.12.",
    " Automated upload key kbf_live_11223344556677889900aabb assigned to shift supervisor Priya Nair (priya.nair@kestrel-bio.example).",
    " On-call pager 555-0176; backup alert email ops-alerts@kestrel-bio.example from node 172.16.9.204.",
    " Signed by QA reviewer David Ortiz, david.ortiz@kestrel-bio.example, direct line 555-0119.",
    " Lab gateway 10.88.14.51 authenticated with kbf_live_deadbeef0011223344556677; notify qa@kestrel-bio.example.",
    " Shift handoff desk 555-0163; archive copy sent to r.patel@kestrel-bio.example.",
]

# HTML/mojibake wrappers applied to ~30 clean docs to prove Stage 1 cleaning
def wrap_html_noise(title, body, idx):
    if idx % 3 == 0:
        return (
            f"<html><head><title>{title} | Kestrel Wiki</title>"
            f"<script>window.__analytics='disabled';</script></head><body>"
            f"<nav>Home | Protocols | Equipment | Sign In | Cookie Settings</nav>"
            f"<div class='cookie-banner'>We use cookies to improve your browsing experience. Accept All | Reject All</div>"
            f"<main><h1>{title}</h1><p>{body.replace('percent', 'percentâ€”verified')}</p></main>"
            f"<footer>Copyright 2026 Kestrel Biofoundry. All rights reserved. Privacy Policy | Terms of Use</footer>"
            f"</body></html>"
        )
    elif idx % 3 == 1:
        return f"### {title}\n\n{body.replace('degrees', 'degreesÂ°')}\n\nSubscribe to our newsletter | Back to top | Print this page"
    return f"{title}\n\n{body}"

# 16 Non-English documents (French, German, Spanish partner lab notes)
NON_ENGLISH_DOCS = [
    ("fr", "Protocole de fermentation en mode fed-batch pour Pichia pastoris. Maintenir l'oxygène dissous au-dessus de trente pour cent de saturation grâce à la cascade d'agitation et d'enrichissement en oxygène. Échantillonner le bouillon toutes les quatre heures pour mesurer la biomasse humide et le glucose résiduel dans le bioréacteur de production."),
    ("fr", "Calibration des sondes d'oxygène dissous optiques avant la stérilisation vapeur en place des cuves inox de cinq cents litres. Vérifier le point zéro sous azote pendant dix minutes jusqu'à la stabilisation complète du signal brut, puis valider la pente à cent pour cent sous air."),
    ("fr", "Filtration tangentielle sur membranes polyéthersulfone de trente kilodaltons après clarification par centrifugation continue. Maintenir la pression transmembranaire à un virgule deux bar et réaliser six diavolumes de diafiltration dans le tampon phosphate de sodium."),
    ("fr", "Validation des cycles de nettoyage en place à la soude caustique deux pour cent chauffée à soixante-quinze degrés Celsius pendant quarante-cinq minutes. Contrôler la conductivité de l'eau de rinçage final et le carbone organique total avant le redémarrage du lot."),
    ("fr", "Contrôle qualité par chromatographie liquide haute performance des acides organiques dans le surnageant de culture. Quantifier l'acétate, le lactate et le formiate pour détecter tout débordement métabolique pendant la phase d'alimentation exponentielle."),
    ("fr", "Conservation des banques cellulaires maîtresses à moins quatre-vingts degrés Celsius dans du glycérol de qualité pharmaceutique à quinze pour cent. Décongeler trois ampoules sentinelles après soixante-douze heures pour vérifier la viabilité cellulaire."),
    ("de", "Standardarbeitsanweisung für die Fed-Batch-Fermentation im Zweitausend-Liter-Bioreaktor. Der Gelöstsauerstoff muss während der gesamten Produktionsphase über dreißig Prozent Luftsättigung gehalten werden, um die Bildung von Acetat und Ethanol zuverlässig zu verhindern."),
    ("de", "Dampfsterilisation der Produktionsfermenter bei mindestens einhunderteinundzwanzig Komma fünf Grad Celsius für dreißig Minuten an allen kritischen Kaltstellen. Die drahtlosen Temperaturfühler werden am Bodenventil und am Abluftkondensator positioniert."),
    ("de", "Anionenaustauschchromatographie zur Aufreinigung industrieller Enzyme nach der Ultrafiltration. Die Säule wird mit zwanzig Millimolar Tris-Puffer bei pH acht äquilibriert und anschließend über einen linearen Natriumchlorid-Gradienten eluiert."),
    ("de", "Bestimmung von Wirtszellproteinen mittels validiertem Sandwich-ELISA-Verfahren vor der Chargenfreigabe. Die Wiederfindungsrate der internen Kontrollen muss zwischen achtzig und einhundertzwanzig Prozent liegen."),
    ("de", "Vorbeugung von Bakteriophagen-Kontaminationen in bakteriellen Fermentationsbereichen durch doppelte Sterilluftfilter und wöchentlichen Wechsel der Desinfektionsmittel. Bei plötzlichem Abfall der optischen Dichte wird der Tank sofort isoliert."),
    ("es", "Procedimiento operativo estándar para la calibración de sensores ópticos de oxígeno disuelto en biorreactores de acero inoxidable de quinientos litros. Verifique el punto cero con nitrógeno puro durante diez minutos antes de ajustar el cien por ciento de saturación con aire."),
    ("es", "Clarificación del caldo de fermentación mediante centrifugación de discos a ocho mil quinientos g antes de la ultrafiltración tangencial. Mantenga una presión transmembrana constante de uno coma dos bares para evitar el ensuciamiento rápido de la membrana."),
    ("es", "Perfilado de ácidos orgánicos por cromatografía líquida de alta resolución para detectar desbordamiento de acetato durante la alimentación concentrada de glucosa. Calibre la curva estándar entre cero coma uno y veinte gramos por litro."),
    ("es", "Control de temperatura de salida en el secado por aspersión de formulaciones enzimáticas con maltodextrina. Mantenga la humedad residual del polvo entre cuatro y cinco coma cinco por ciento para asegurar veinticuatro meses de estabilidad."),
    ("es", "Validación de la integridad de filtros hidrofóbicos de venteo mediante prueba de punto de burbuja antes y después de cada campaña de producción. Cualquier lectura inferior al límite requiere una investigación de desviación de calidad."),
]

# 28 Rule-based quality filter failures
RULE_FAILURES = [
    # 8 Too short / stubs
    ("stub", "TODO: add bioreactor SOP here later."),
    ("stub", "Draft page — Kestrel Biofoundry wiki placeholder."),
    ("stub", "See attached PDF for fermentation parameters. Meeting moved to Thursday."),
    ("stub", "Batch 402 completed. Yield OK. Closing ticket."),
    ("stub", "404 Not Found. The requested protocol page has moved."),
    ("stub", "Access denied. Please log in with SSO to view this lab notebook."),
    ("stub", "Empty export from legacy Confluence space KB-OPS."),
    ("stub", "Test upload 12345 — delete after migration."),
    # 7 High symbol / corrupted dump
    ("symbols", "###@@@$$$%%%^^^&&&*** 0x4F 0x9A 0x22 ||| ::: ;;; <<< >>> === +++ --- 99812.44,NaN,NaN,ERR_CRC,0x00FF,###,@@@,%%%,,,;;;:::||| 11.2,11.3,ERR,ERR,$$$,***,^^^,&&&,(((,))) 0xDEADBEEF 0xCAFEBABE :::;;;|||"),
    ("symbols", "PLC_DUMP: [0,0,1,0,1,1,0,0,1,0,1,1,0,0,1,0,1,1,0,0] || TAG_01=99.4;TAG_02=NaN;TAG_03=###;TAG_04=***;TAG_05=!!!;TAG_06=???;TAG_07=$$$;TAG_08=%%%;TAG_09=^^^;TAG_10=&&&;CRC=0x99FA"),
    ("symbols", "----====++++****####@@@@%%%%^^^^&&&&((((()))))____----====++++****####@@@@ 44.2|44.3|44.1|NaN|NaN|ERR|ERR|---|===|+++|***|###|@@@|%%%"),
    ("symbols", "{\"t\":170001,\"v\":[0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,1.0],\"e\":[\"###\",\"@@@\",\"$$$\",\"%%%\",\"***\"],\"x\":[[1,2],[3,4],[5,6],[7,8],[9,0]],\"crc\":\"0x8821FA\"}"),
    ("symbols", "Traceback (most recent call last): File \"/opt/plc/read.py\", line 44, in <module> ||| 0x00 0xFF 0x12 0x34 0x56 0x78 0x9A 0xBC === +++ *** ### @@@ $$$ %%% ^^^ &&&"),
    ("symbols", "RAW_SENSOR_FRAME: 12.01,12.02,12.01,12.00,12.01,12.02,12.03,12.01,12.00,11.99,12.01,12.02,12.01,12.00,12.01,12.02,12.03,12.01,12.00,11.99,12.01,12.02,12.01,12.00"),
    ("symbols", ">>>>> <<<<< ===== +++++ ----- ***** ##### @@@@@ $$$$$ %%%%% ^^^^^ &&&&& !!!!! ????? ;;;;; ::::: ||||| ///// \\\\\\\\\\ 00000 11111 22222 33333"),
    # 7 Stuck log loops / extreme n-gram repetition
    ("repetition", " ".join(["bioreactor probe heartbeat ok temperature normal pressure nominal"] * 12)),
    ("repetition", " ".join(["waiting for steam in place valve confirmation retry attempt"] * 11)),
    ("repetition", " ".join(["fermentation optimization best enzyme yield bioreactor scale up industrial biotech"] * 10)),
    ("repetition", " ".join(["syncing LIMS batch record to archive server please wait"] * 12)),
    ("repetition", " ".join(["pump feed rate calibration check passed no error detected"] * 11)),
    ("repetition", " ".join(["download our free biotech whitepaper click here to subscribe today"] * 10)),
    ("repetition", " ".join(["dissolved oxygen sensor polling active status code green nominal"] * 12)),
    # 6 Boilerplate-dominated pages
    ("boilerplate", "Accept All Cookies. Manage Cookie Preferences. Necessary Cookies. Analytics Cookies. Marketing Cookies. Privacy Policy. Terms of Service. Sign In. Create Account. Forgot Password. Contact Us. Careers. Press Releases. Investor Relations. Copyright 2026 All Rights Reserved. Subscribe to Newsletter. Follow us on Social Media. Back to Top. Print Page. Share Link. Sitemap. Accessibility Statement. Legal Notice. Cookie Settings. Reject All Cookies. Preferences Saved. Continue to Site. Menu. Search. Login. Register. Help Center. Support Portal."),
    ("boilerplate", "Privacy Policy Terms of Use Cookie Policy All Rights Reserved Copyright 2026 Sign In Register Forgot Password Subscribe Newsletter Unsubscribe Contact Support Help Center FAQ Sitemap Legal Disclaimer Accessibility Statement Manage Preferences Accept Cookies Reject Cookies Navigation Menu Home About Us Products Services Pricing Blog Careers Press."),
    ("boilerplate", "Skip to main content. Toggle navigation. Home. Products. Solutions. Resources. Documentation. Login. Sign Up. Cookie Notice: This website uses essential cookies. Click Accept All to continue or Manage Settings to opt out. Footer Links: Privacy Policy, Terms of Service, Security, Compliance, Status Page, Contact Sales, All Rights Reserved."),
    ("boilerplate", "You are currently viewing a cached version of this intranet page. Sign in with your corporate account to continue. Password expired? Reset password. Two-factor authentication required. Need help? Contact IT Helpdesk. Privacy Policy | Terms of Use | Cookie Settings | Legal Notice | Copyright 2026."),
    ("boilerplate", "Newsletter Signup. Enter your email address to receive weekly updates. Unsubscribe at any time. By clicking Subscribe you agree to our Terms of Service and Privacy Policy. Share on LinkedIn. Share on X. Copy Link. Print Article. Related Articles. Popular Posts. Recent Comments. All Rights Reserved."),
    ("boilerplate", "Table of Contents. Jump to section. Previous Page. Next Page. Edit this page. View History. Page Information. Permanent Link. Cite this Page. Download as PDF. Printable Version. Privacy Policy. About Wiki. Disclaimers. Terms of Use. Desktop View. Mobile View. Cookie Statement. All Rights Reserved."),
]

# 16 Semantic paraphrases (same meaning as BASE_TOPICS[0..15], completely reworded -> low lexical Jaccard, high cosine sim!)
SEMANTIC_PARAPHRASES = [
    (0, "For Pichia pastoris KB-412 fed-batch runs, keep oxygen saturation over thirty percent by linking impeller speed with supplemental oxygen flow. Switch from batch glycerol to an exponential glucose feed without methanol once alkali addition stays flat for a quarter hour. Hold the growth rate near 0.08 per hour so overflow acetate stays negligible and secreted enzyme folds properly, checking wet biomass, leftover sugar, and exhaust gas ratios every four hours."),
    (1, "Before running steam sterilization on 500L stainless fermenters, calibrate optical oxygen sensors. Check the zero baseline under pure nitrogen sparging for ten minutes until raw phase readings settle within 0.02 degrees. Once sterilized and cooled to 30 C with 1 vvm airflow at 350 rpm, lock in the full-scale span and document probe slope, T90 lag, and membrane batch ID prior to seeding."),
    (2, "Overdosing silicone defoamer during dense yeast cultures cuts oxygen mass transfer by roughly a third and clogs ultrafiltration membranes later. Set the foam conductivity probe with a twelve-second delay and limit pulse additions to 0.25 mL per liter-hour using diluted food-grade polypropylene glycol, tracking total defoamer used against filtration flux drop."),
    (3, "Confirm steam sterilization performance in Kestrel production tanks using wireless temperature sensors positioned at the bottom discharge valve, top condenser drain, and sample trap. Every cold location must exceed 121.5 C continuously for half an hour at 1.1 bar pressure, automatically resetting the countdown if any reading falls under 121 C."),
    (4, "Remove cells from harvest broth with a disc-stack centrifuge at 8500 g prior to 30 kDa polyethersulfone ultrafiltration. Hold transmembrane pressure near 1.2 bar and tangential flow at 6 LMH-equivalents per square meter to avoid gel buildup, concentrate five-fold, and buffer-exchange across six diavolumes of pH 7.2 sodium phosphate."),
    (5, "Apply buffer-exchanged enzyme onto a strong quaternary-amine anion resin equilibrated in 20 mM Tris pH 8.0 under 3.5 mS/cm conductivity. Strip host nucleic acids with three column volumes of 50 mM salt, then elute across a ten-volume gradient up to 400 mM sodium chloride, pooling peaks above 250 mAU at 280 nm."),
    (6, "Determine trace host-cell proteins in finished Kestrel enzyme batches with a validated sandwich immunoassay spanning 2 to 200 ng/mL. Run three duplicate serial dilutions plus 25 ng/mL spike recoveries; release requires 80 to 120 percent recovery, under 10 percent CV, and total HCP below 100 ppm."),
    (7, "Quantify bacterial endotoxins via 60-minute kinetic chromogenic plates held at 37 C. Dilute process samples fifty-fold or higher in pyrogen-free water to eliminate divalent ion interference, ensuring positive spikes recover within 50 to 200 percent and calibration linearity beats 0.990."),
    (8, "Swap the endogenous glucoamylase promoter in Aspergillus niger KB-904 by co-delivering Cas9 RNP complexes alongside a linear repair template flanked by 1 kb homology arms. Isolate colonies using pyrG counter-selection, confirm single-locus insertion by junction PCR and qPCR, and bank verified glycerol stocks at -80 C."),
    (9, "Keep inoculation volume fixed at five percent across every scale-up step from flask to 10L, 100L, and 2000L production tanks. Move seed cultures mid-exponentially at OD600 12 to 18 so lag stays under two hours, confirming clean microscopy and zero phage plaques before sterile transfer."),
    (10, "Plumb the magnetic-sector exhaust analyzer behind a heated 0.2-micron hydrophobic filter to log oxygen consumption and carbon dioxide output every minute. Whenever respiratory quotient climbs past 1.05 during aerobic glucose feeding, cut nutrient feed by ten percent to curb ethanol or acid overflow."),
    (11, "Make 1000x trace mineral concentrate by dissolving iron, zinc, copper, manganese, and molybdenum salts in 50 mM citric acid so hydroxides do not precipitate. Sterile-filter through 0.22-micron PES into light-blocking amber bottles instead of autoclaving, and refrigerate at 4 C for up to three months."),
    (12, "Stabilize purified enzyme liquid with 4 percent trehalose and 0.02 percent polysorbate 80 prior to freeze-drying. Cool shelves at 0.5 C per minute down to -45 C for a three-hour freeze hold, then run primary sublimation at -20 C and 100 mTorr until Pirani and capacitance vacuum gauges match within 5 mTorr."),
    (13, "Scale filamentous mold cultivations from 20L to 1000L by matching impeller peripheral velocity between 3.5 and 5.0 m/s instead of fixed rpm. Speeds above 6.5 m/s shear hyphae, thicken the broth, and hurt productivity, so pair bottom Rushton blades with upper axial hydrofoils."),
    (14, "Execute automated CIP cleaning with 75 C two-percent caustic soda for 45 minutes through 2.5-bar rotary spray balls. Rinse with WFI until return conductivity falls under 5 uS/cm and TOC drops below 500 ppb, swabbing impeller shaft seals quarterly for residual protein."),
    (15, "Measure broth acetate, lactate, formate, succinate, and pyruvate on a 60 C ion-exclusion HPLC column running 5 mM sulfuric acid at 0.6 mL/min with RI and 210 nm UV detection. Calibrate from 0.1 to 20 g/L and trigger an alert whenever production-phase acetate exceeds 2.5 g/L."),
]

# 14 Low-quality fluent fluff / SEO filler / vague chatter (passes rules & dedup, caught by Model-Based Classifier!)
LOW_QUALITY_FLUFF = [
    "In today's fast-paced world of modern innovation, organizations everywhere are constantly looking for exciting new ways to unlock synergy and transform their operational excellence. Teams that embrace forward-thinking mindsets often discover remarkable opportunities to elevate their strategic journey and deliver lasting value to stakeholders across every single department and business unit.",
    "Welcome to our weekly community roundup! We hope everyone had a fantastic weekend filled with sunshine, great coffee, and relaxing walks in the park. Don't forget to bring your reusable mug to the third-floor breakroom this Friday afternoon for our monthly trivia game and seasonal pastry tasting event.",
    "Have you ever wondered why some companies grow faster than others? The secret is simple: great teamwork, clear communication, and a passion for winning every day. By staying agile and keeping customers at the center of every conversation, any ambitious organization can reach new heights in the coming year.",
    "Quick reminder from facilities management: the north parking garage elevator will undergo routine inspection next Tuesday morning between nine and eleven. Please use the east stairwell or south elevator during that window, and remember to display your updated commuter hangtag on the rearview mirror.",
    "Top ten reasons why collaboration matters more than ever before! First, people work better together when they share ideas openly. Second, brainstorming sessions spark creativity and boost morale. Third, celebrating small wins keeps everyone motivated and excited about future milestones and upcoming quarterly goals.",
    "Looking for the ultimate guide to boosting productivity at your desk? Start your morning with a clean workspace, drink plenty of water, take short stretching breaks every hour, and write down three simple priorities on a sticky note. Small daily habits truly add up to big personal breakthroughs over time.",
    "Our annual summer picnic was an unforgettable afternoon of laughter, lawn games, and delicious grilled food! A huge thank you to the volunteer committee for organizing the raffle prizes, setting up the shade tents, and making sure friends and family felt warmly welcomed from start to finish.",
    "Digital transformation is not just a buzzword anymore; it is a holistic cultural shift that empowers visionary leaders to reimagine what is possible. When you align people, purpose, and passion, you build resilient momentum that carries your brand confidently into tomorrow's dynamic global marketplace.",
    "Friendly note from the office kitchen crew: please label your lunch containers with your name and date before placing them in the refrigerator. Every Friday at five o'clock, any unlabeled items left behind will be cleared out so the shelves stay fresh, tidy, and ready for Monday morning.",
    "Why storytelling is the superpower every modern professional needs right now. Facts tell, as the old saying goes, but compelling stories truly inspire hearts and minds. Practice opening your next presentation with a relatable personal anecdote and watch how quickly the entire room leans forward to listen.",
    "Exciting announcement! We are thrilled to unveil our refreshed company merch store featuring cozy fleece hoodies, insulated stainless tumblers, embroidered baseball caps, and canvas tote bags in four vibrant seasonal colors. Place your order before the end of the month to enjoy complimentary campus delivery.",
    "Sometimes the best thing you can do during a busy afternoon is step outside for five minutes of fresh air and let your mind wander. Many creative thinkers swear by short walks around the block to reset their energy, clear away mental clutter, and return feeling refreshed and optimistic.",
    "Are you ready to take your career trajectory to the next level? Networking authentically, seeking out generous mentors, and staying endlessly curious about emerging trends are timeless ingredients for long-term fulfillment. Remember that every meaningful journey begins with a single confident step forward.",
    "Congratulations to everyone who participated in last Saturday's charity five-kilometer fun run! Together our runners, walkers, and enthusiastic cheerleaders raised funds for local youth robotics clubs and community gardens. Check out the photo gallery on the internal portal to spot your favorite finish-line smiles.",
]

docs = []
doc_id = 1

def add_doc(text, source, ground_truth, cluster_id=None, has_pii=False):
    global doc_id
    docs.append({
        "id": f"kbf_{doc_id:04d}",
        "source": source,
        "ground_truth": ground_truth,
        "cluster_id": cluster_id,
        "has_pii": has_pii,
        "text": text,
    })
    doc_id += 1

# 1. 60 core clean technical documents (some wrapped in HTML/mojibake noise, 8 with synthetic PII)
for idx, (title, cat, body) in enumerate(BASE_TOPICS):
    has_pii = idx < len(PII_SNIPPETS)
    full_body = body + (PII_SNIPPETS[idx] if has_pii else "")
    raw_text = wrap_html_noise(title, full_body, idx)
    add_doc(raw_text, f"wiki/{cat}", "clean_technical", cluster_id=f"topic_{idx:02d}", has_pii=has_pii)

# 2. 16 Non-English documents
for idx, (lang, text) in enumerate(NON_ENGLISH_DOCS):
    add_doc(text, f"partner_lab/{lang}", f"non_english_{lang}")

# 3. 28 Rule-based filter failures
for kind, text in RULE_FAILURES:
    add_doc(text, f"crawl/{kind}", f"rule_fail_{kind}")

# 4. 22 Exact duplicates (byte-identical copies after Stage 1 normalization of BASE_TOPICS[0..21])
for idx in range(22):
    title, cat, body = BASE_TOPICS[idx]
    has_pii = idx < len(PII_SNIPPETS)
    full_body = body + (PII_SNIPPETS[idx] if has_pii else "")
    add_doc(f"{title}\n\n{full_body}", f"s3_mirror/{cat}", "exact_duplicate", cluster_id=f"topic_{idx:02d}", has_pii=has_pii)

# 5. 24 Fuzzy near-duplicates (same SOP with updated header/revision date + 1-2 minor word tweaks -> Exact misses, MinHash LSH catches!)
for idx in range(24):
    base_idx = idx % 30
    title, cat, body = BASE_TOPICS[base_idx]
    rev_num = 2 + (idx % 4)
    tweaked = body.replace("every four hours", "every 4 hours").replace("30 minutes", "35 minutes").replace("121.5", "121.8")
    near_text = (
        f"[REV {rev_num}.1 — Updated 2026-11-{(idx % 20) + 1:02d} — Kestrel Biofoundry SOP-{100+base_idx}]\n\n"
        f"{title}\n\n{tweaked} Approved for pilot and commercial plant execution."
    )
    add_doc(near_text, f"confluence_export/{cat}", "fuzzy_near_duplicate", cluster_id=f"topic_{base_idx:02d}")

# 6. 16 Semantic paraphrases (Exact & MinHash LSH both miss, Semantic Embedding Dedup catches!)
for base_idx, para_text in SEMANTIC_PARAPHRASES:
    title, cat, _ = BASE_TOPICS[base_idx]
    add_doc(f"Lab Bench Summary — {cat.upper()} Note #{base_idx+1}\n\n{para_text}", f"lab_notes/{cat}", "semantic_paraphrase", cluster_id=f"topic_{base_idx:02d}")

# 7. 14 Low-quality fluent fluff docs (passes rules & all 3 dedup tiers, Model-Based Quality Classifier catches!)
for idx, fluff in enumerate(LOW_QUALITY_FLUFF):
    add_doc(fluff, "intranet/blog", "low_quality_fluff")

assert len(docs) == 180, f"Expected 180 docs, got {len(docs)}"

out_dir = Path(__file__).resolve().parent / "data"
out_dir.mkdir(parents=True, exist_ok=True)
out_path = out_dir / "raw_corpus.jsonl"
with out_path.open("w", encoding="utf-8") as f:
    for d in docs:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")

from collections import Counter
counts = Counter(d["ground_truth"] for d in docs)
print(f"Generated {len(docs)} raw documents at {out_path}")
for k, v in sorted(counts.items()):
    print(f"  {k:24s}: {v}")
