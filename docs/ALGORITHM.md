# Allocation algorithm 2.0.0

For each animal i and group g, define binary x(i,g). Each animal has exactly one assigned group. For every group, the total lies between floor(N/G) and ceil(N/G), and at least one animal is assigned to it. Within each stratum or block of size m, the group count lies between floor(m/G) and ceil(m/G). A configured cage cap limits the sum for each cage and group throughout the study.

Strata use the tuple of selected metadata values. Weight strata use floor(weight / 5) in the supplied units. Block mode first permutes the input with the seed and divides it using fixed or drawn positive group-count multiples. It includes a shorter final block. These blocks describe allocation partitions and carry no claim of chronological or nuisance-variable blocking.

A seeded, iterative depth-first search follows a shuffled order and optional preferences. Upper quotas and remaining lower quotas prune branches. The search returns the first feasible solution. An exhausted tree or a cage count beyond aggregate capacity proves infeasibility for the selected partitions. The 250,000-trial default can stop with unknown feasibility. A separate check verifies exact ID coverage, group membership, size balance and cage counts on every successful result.

Group size, cage occupancy and projected weight mean guide candidate ordering. No optimization or uniform sampling guarantee follows. Use the same ordered inputs, normalized configuration, seed and algorithm version for replay.
