# Lantern Tide: Game Design Document

## Overview

Title: Lantern Tide

Genre: Cozy top-down puzzle adventure

Platform: PC (keyboard and controller)

Play length: about 2 hours

Team: 4 students, one semester

You play as Ione, a young lighthouse keeper on the island of Saltmere. A storm has scattered
the lighthouse's lenses across the island. Ione must recover them before the fishing fleet
returns at dawn.

## Pillars

- Calm, cozy atmosphere: no combat, no fail states, no timers.
- Light-and-shadow puzzles: every puzzle is about redirecting light.
- A small island that the player learns by heart.

## Game Loop

### Core Loop

1. Explore a district of the island.
2. Find a light puzzle (mirrors, prisms, shutters).
3. Solve it to earn a Lens Shard.
4. Return shards to the lighthouse to light a new beam, which opens a new district.

### Loop Characteristics

Puzzles take 3 to 8 minutes each. There is no combat; the only "enemy" is darkness, which
hides paths until the player lights them.

## Mechanics

### Light Puzzles

- Mirrors rotate in 45-degree steps and reflect the beam.
- Prisms split one beam into two colours.
- Shutters block light and are opened with levers.

### Type A and Type B Crystals

- Type A crystals glow when hit by white light and open nearby gates.
- Type B crystals only react to coloured light from a prism.

### The Lamp Room

The Lamp Room at the top of the lighthouse requires 3 keys:

- Key #1: from the Fishmonger's cellar (Level 02).
- Key #2: from the Tide Pools puzzle (Level 04).
- Key #3: from the Storm Warden (Level 06).

## Characters

### Ione

The player character. Seventeen, patient, a little afraid of the dark.

### Old Marrow

The retired keeper who gives hints by radio. He never leaves the lighthouse kitchen.

### The Storm Warden

Not a boss fight. A giant, gentle spirit of the storm who asks Ione three riddles about light.
Answering all three earns Key #3.

## Levels

### Level 01 Harbour

Tutorial. Teaches mirrors only.

### Level 02 Fishmonger's Cellar

Introduces shutters and levers. Reward: Key #1.

### Level 04 Tide Pools

Water reflects light; the tide changes every 2 minutes. Reward: Key #2.

### Level 06 Storm Cliffs

Home of the Storm Warden. Reward: Key #3.

## Art and Audio

- Soft pastel palette, hand-painted backgrounds.
- Music: solo piano and harp. Each district adds one instrument.
