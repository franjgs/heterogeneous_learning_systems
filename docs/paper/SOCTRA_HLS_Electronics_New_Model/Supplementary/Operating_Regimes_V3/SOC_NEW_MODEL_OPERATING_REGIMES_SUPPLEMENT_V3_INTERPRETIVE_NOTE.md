# V3 interpretation clarification

The stationary `rho` values plotted are nominal offered arrival rates divided by the shared-roster LP reference throughput. A nominal value of 1.005 is below the configured WAPS high trigger of 1.20, but stochastic Poisson arrivals in a rolling four-hour window can temporarily exceed that trigger. Therefore, do not state that HLS-B never switches in stationary 3.5× episodes. Report the nominal ratio and the configured threshold separately; any realized trigger crossing or mode switch is episode-dependent.

The stationary 3.5× HLS-B−P1 mean contrast is tail-sensitive: +0.01538 (paired 95% t CI +0.00572 to +0.02505), with 51/100 seed-level differences positive and median difference approximately +0.0040. The mean CI supports a positive average in this synthetic sample, but the sign count and median caution against describing a typical-seed or universal advantage. All V3 regime-map confidence intervals are pointwise and unadjusted for multiple cells.

On the separate raw on-time SLA, P1 has the unique highest cell mean in 17/20 transient conditions; in the remaining three, all policies are tied at 1.000. The R/N leader map and SLA comparison are not interchangeable: P1's timeliness advantage does not make it the leader on the quality-and-punctuality composite in the tested pulse grid.
