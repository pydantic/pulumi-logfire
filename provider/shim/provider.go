package shim

import (
	"github.com/hashicorp/terraform-plugin-framework/provider"
	upstream "github.com/pydantic/terraform-provider-logfire/shim"
)

const upstreamProviderVersion = "0.3.5"

// New returns the upstream provider constructor for the bridge.
func New(version string) func() provider.Provider {
	return upstream.New(
		upstreamProviderVersion,
		upstream.WithDashboardManager("Pulumi"),
		upstream.WithUserAgent(userAgent(version)),
	)
}

func userAgent(version string) string {
	const suffix = "terraform-provider-logfire/" + upstreamProviderVersion
	if version == "" {
		return suffix
	}
	return "pulumi-logfire/" + version + " " + suffix
}
