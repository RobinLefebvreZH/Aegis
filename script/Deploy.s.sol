// SPDX-License-Identifier: Apache-2.0
pragma solidity 0.8.34;

import {Script, console} from "forge-std/Script.sol";
import {AegisRegister} from "../contracts/AegisRegister.sol";

/// @notice Sepolia deployment of AegisRegister. The broadcaster becomes the issuer. It admits the device
/// and the two synthetic holders of firmware/aegis_rules.json, then issues 1,000 shares to the device.
///   DEVICE_ADDRESS=0x... forge script script/Deploy.s.sol --rpc-url sepolia --account <name> \
///     --broadcast --slow --skip-simulation --priority-gas-price 10000
contract Deploy is Script {
    address internal constant HOLDER_B = 0xD629Fe69B0a3B8Fce5f190f690B3E8E81179cBf9;
    address internal constant HOLDER_D = 0x00000000000000000000000000000000000000D1;

    function run() external {
        require(block.chainid == 11155111 || block.chainid == 31337, "Sepolia or a local chain only");
        address device = vm.envAddress("DEVICE_ADDRESS");
        vm.startBroadcast();
        AegisRegister register = new AegisRegister(msg.sender);
        register.setEligible(device, true);
        register.setEligible(HOLDER_B, true);
        register.setEligible(HOLDER_D, true);
        register.issue(device, 1000);
        vm.stopBroadcast();
        console.log("AegisRegister", address(register));
        console.log("1000 shares issued to the device", device);
    }
}
