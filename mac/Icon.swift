import Foundation
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers

// Render the same 40-unit UC path as the workbench, inverted for the Dock.
let colorSpace = CGColorSpace(name: CGColorSpace.sRGB)!
func color(_ rgb: Int, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(colorSpace: colorSpace, components: [
        CGFloat((rgb >> 16) & 255) / 255, CGFloat((rgb >> 8) & 255) / 255,
        CGFloat(rgb & 255) / 255, alpha
    ])!
}

func render(_ size: Int, to file: URL) {
    let canvas = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8,
                           bytesPerRow: size * 4, space: colorSpace,
                           bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let scale = CGFloat(size) / 1024
    canvas.translateBy(x: 0, y: CGFloat(size))
    canvas.scaleBy(x: scale, y: -scale)
    let tile = CGPath(roundedRect: CGRect(x: 98, y: 98, width: 828, height: 828),
                      cornerWidth: 188, cornerHeight: 188, transform: nil)
    canvas.saveGState()
    canvas.setShadow(offset: CGSize(width: 0, height: -12 * scale), blur: 28 * scale,
                     color: color(0x122758, 0.32))
    canvas.addPath(tile)
    canvas.setFillColor(color(0x214DE3))
    canvas.fillPath()
    canvas.restoreGState()
    canvas.addPath(tile)
    canvas.clip()
    let fill = CGGradient(colorsSpace: colorSpace,
                          colors: [color(0x143ADD), color(0x2C68FF), color(0x58B8FF)] as CFArray,
                          locations: [0, 0.56, 1])!
    canvas.drawLinearGradient(fill, start: CGPoint(x: 204, y: 925), end: CGPoint(x: 834, y: 52),
                              options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
    let glow = CGGradient(colorsSpace: colorSpace,
                          colors: [color(0x91D9FF, 0.53), color(0x91D9FF, 0)] as CFArray,
                          locations: [0, 1])!
    let center = CGPoint(x: 685, y: 62)
    canvas.drawRadialGradient(glow, startCenter: center, startRadius: 12,
                              endCenter: center, endRadius: 515, options: [.drawsBeforeStartLocation])
    canvas.addPath(tile)
    canvas.setLineWidth(9)
    canvas.setStrokeColor(color(0xFFFFFF, 0.23))
    canvas.strokePath()

    // The narrow tinted seam makes both interlocking strokes legible at 16 pt.
    canvas.translateBy(x: 195, y: 196)
    canvas.scaleBy(x: 15.35, y: 15.35)
    canvas.setLineCap(.round)
    canvas.setLineJoin(.round)
    canvas.setLineWidth(7.7)
    canvas.setStrokeColor(color(0xFFFFFF))
    let stem = CGMutablePath()
    stem.move(to: CGPoint(x: 9, y: 7))
    stem.addLine(to: CGPoint(x: 5.6, y: 20.1))
    stem.addCurve(to: CGPoint(x: 22, y: 24), control1: CGPoint(x: 2, y: 34), control2: CGPoint(x: 19.1, y: 36))
    stem.addLine(to: CGPoint(x: 25, y: 13))
    canvas.addPath(stem)
    canvas.strokePath()

    let top = CGMutablePath()
    top.move(to: CGPoint(x: 34.8, y: 9))
    top.addCurve(to: CGPoint(x: 18, y: 16), control1: CGPoint(x: 28, y: 3.8), control2: CGPoint(x: 20, y: 8.7))
    top.addLine(to: CGPoint(x: 16, y: 23))
    canvas.saveGState()
    canvas.addPath(stem)
    canvas.replacePathWithStrokedPath()
    canvas.clip()
    canvas.addPath(top)
    canvas.setStrokeColor(color(0x2966F2))
    canvas.setLineWidth(size <= 32 ? 11 : 9.7)
    canvas.strokePath()
    canvas.restoreGState()
    canvas.addPath(top)
    canvas.setStrokeColor(color(0xFFFFFF))
    canvas.setLineWidth(7.7)
    canvas.strokePath()

    canvas.translateBy(x: 1.6, y: 0)
    canvas.move(to: CGPoint(x: 21, y: 34))
    canvas.addCurve(to: CGPoint(x: 35.5, y: 28.2), control1: CGPoint(x: 26.7, y: 36.2), control2: CGPoint(x: 32.6, y: 33.5))
    canvas.addLine(to: CGPoint(x: 28.9, y: 24.8))
    canvas.addCurve(to: CGPoint(x: 24.8, y: 27.4), control1: CGPoint(x: 27.7, y: 27), control2: CGPoint(x: 26.4, y: 27.5))
    canvas.addCurve(to: CGPoint(x: 21, y: 34), control1: CGPoint(x: 24.1, y: 30), control2: CGPoint(x: 22.9, y: 32.3))
    canvas.closePath()
    canvas.setFillColor(color(0xFFFFFF))
    canvas.fillPath()

    let destination = CGImageDestinationCreateWithURL(file as CFURL, UTType.png.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(destination, canvas.makeImage()!, nil)
    precondition(CGImageDestinationFinalize(destination), "Could not write \(file.path)")
}

let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
// Modern ICNS entries are length-prefixed original PNGs. Write the container
// directly so headless builds do not depend on the iconutil conversion service.
func chunk(_ type: String, data: Data) -> Data {
    var result = Data(type.utf8)
    var bytes = UInt32(data.count + 8).bigEndian
    withUnsafeBytes(of: &bytes) { result.append(contentsOf: $0) }
    result.append(data)
    return result
}
var entries = Data()
for (points, normal, retina) in [(16, "icp4", "ic11"), (32, "icp5", "ic12"),
                                (128, "ic07", "ic13"), (256, "ic08", "ic14"), (512, "ic09", "ic10")] {
    for factor in [1, 2] {
        let suffix = factor == 2 ? "@2x" : ""
        let filename = "icon_\(points)x\(points)\(suffix).png"
        let file = directory.appendingPathComponent(filename)
        render(points * factor, to: file)
        entries.append(chunk(factor == 1 ? normal : retina, data: try Data(contentsOf: file)))
    }
}
let target = URL(fileURLWithPath: CommandLine.arguments[2])
try chunk("icns", data: entries).write(to: target)
guard let source = CGImageSourceCreateWithURL(target as CFURL, nil),
      CGImageSourceGetCount(source) == 10 else { fatalError("Invalid ICNS container") }
