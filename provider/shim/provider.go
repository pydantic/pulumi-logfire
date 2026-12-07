package shim

import (
	"runtime/debug"
	"strings"

	"github.com/hashicorp/terraform-plugin-framework/provider"
	upstream "github.com/pydantic/terraform-provider-logfire/shim"
)

const (
	upstreamModulePath = "github.com/pydantic/terraform-provider-logfire"
	devUpstreamVersion = "dev"
)

var upstreamProviderVersion = readUpstreamProviderVersion()

// New returns the upstream provider constructor for the bridge.
func New(version string) func() provider.Provider {
	return upstream.New(
		upstreamProviderVersion,
		upstream.WithDashboardManager("Pulumi"),
		upstream.WithUserAgent(userAgent(version, upstreamProviderVersion)),
	)
}

func readUpstreamProviderVersion() string {
	info, ok := debug.ReadBuildInfo()
	if !ok {
		return devUpstreamVersion
	}
	return upstreamVersionFromBuildInfo(info)
}

func upstreamVersionFromBuildInfo(info *debug.BuildInfo) string {
	if info == nil {
		return devUpstreamVersion
	}
	for _, dep := range info.Deps {
		if dep.Path != upstreamModulePath {
			continue
		}
		version := dep.Version
		if dep.Replace != nil && dep.Replace.Version != "" {
			version = dep.Replace.Version
		}
		version = strings.TrimPrefix(strings.TrimSpace(version), "v")
		if version == "" || version == "(devel)" {
			return devUpstreamVersion
		}
		return version
	}
	return devUpstreamVersion
}

func userAgent(version, upstreamVersion string) string {
	suffix := "terraform-provider-logfire/" + upstreamVersion
	if version == "" {
		return suffix
	}
	return "pulumi-logfire/" + version + " " + suffix
}
