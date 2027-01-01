import { expect, test } from "@playwright/test";

const product={product_code:"SP000001",name:"Sách kiểm thử Lạc Việt",url:"/products/sach-kiem-thu-lac-viet-sp000001",
  description:"Mô tả chi tiết",price:150000,vat:0,stock_quantity:8,image_url:null,publisher:"NXB thử nghiệm",
  authors:"Tác giả thử nghiệm",unit:"Cuốn",product_type:"Sách",brand:null,brand_origin:null,manufactured_at:null};
const detail={...product,description:"Mô tả chi tiết",isbn:"9786040000001",publication_year:2026,
  authors:["Tác giả thử nghiệm"],genres:["Công nghệ"],images:[]};
const otherProduct={...product,product_code:"SP000002",name:"Bộ bút màu Lạc Việt",url:"/products/bo-but-mau-lac-viet-sp000002",
  publisher:null,authors:null,unit:"Hộp",product_type:"Sản phẩm khác",brand:"Lạc Việt",brand_origin:"Việt Nam",
  manufactured_at:"2026-01-01"};
const otherDetail={...otherProduct,description:"Bộ bút màu dùng cho học tập và sáng tạo.",isbn:null,
  publication_year:null,authors:[],genres:[],images:[]};
const emptyCart=()=>({cart_id:1,revision:"",items:[],subtotal:0,item_count:0});
const fullCart=(quantity=1)=>({cart_id:1,revision:"a".repeat(64),items:[{product_code:product.product_code,name:product.name,url:product.url,
  unit_price:product.price,quantity,image_url:null,available_quantity:8,line_total:product.price*quantity}],
  subtotal:product.price*quantity,ghn_available:true,shipping_fee:null,total:null,item_count:quantity});
const address={address_id:1,full_name:"Nguyễn An",phone:"0912345678",province:"Đà Nẵng",
  province_id:1000017,commune:"Phường Hải Châu",ward_id:1000101,
  requires_update:false,
  address_detail:"12 Nguyễn Văn Linh",is_default:true};
const legacyAddress={address_id:3,full_name:"Nguyễn An",phone:"0912345678",province:"Đà Nẵng",
  province_id:null,commune:"Phường Hải Châu",ward_id:null,requires_update:true,
  address_detail:"99 Nguyễn Văn Linh",is_default:true};
const order={order_code:"DH000001",created_at:"2026-12-14T15:00:00Z",status:"CHO_XAC_NHAN",payment_status:"COD_CHO_THU",
  subtotal:150000,discount:0,shipping_fee:30000,total:180000,
  receiver:{name:"Nguyễn An",phone:"0912345678",province:"Đà Nẵng",ward:"Phường Hải Châu",
    address:"12 Nguyễn Văn Linh",province_id:1000017,ward_id:1000101},
  note:null,payment_method:"COD",items:[{product_code:product.product_code,name:product.name,unit_price:150000,vat:0,quantity:1,line_total:150000}],
  status_history:[{previous_status:null,status:"CHO_XAC_NHAN",source:"HE_THONG",updated_by:"STOREFRONT",note:"Đã tiếp nhận",created_at:"2026-12-14T15:00:00Z"}],
  tracking:{
    carrier:"Đội giao hàng Lạc Việt",tracking_code:"LV-000001",
    tracking_url:null,status:"DANG_GIAO",
    delivered_at:null,
    history:[
      {status:"DA_LAY_HANG",description:"Đơn vị vận chuyển đã lấy hàng",location:"Đà Nẵng",created_at:"2026-12-14T16:00:00Z"},
      {status:"DANG_GIAO",description:"Đơn hàng đang trên đường giao",location:"Hải Châu",created_at:"2026-12-14T17:00:00Z"},
    ],
  }};

function savedCommune(body:Record<string,unknown>){
  expect(body).not.toHaveProperty("note");
  expect(body).not.toHaveProperty("province_code");
  expect(body).not.toHaveProperty("commune_code");
  if(body.province_id!==1000017)return;
  return [
    {id:1000101,name:"Phường Hải Châu"},
    {id:1000102,name:"Phường Thanh Khê"},
  ].find(commune=>commune.id===body.ward_id);
}

async function mockApi(
  page:import("@playwright/test").Page,
  options:{staleCart?:boolean;withoutTracking?:boolean;withLegacyAddress?:boolean;existingUnverifiedEmail?:boolean;invalidRegistration?:boolean;emailDeliveryFailed?:boolean}={},
){
  await page.route("**/api/v1/products/images/revision",route=>route.fulfill({json:{files:"a",catalog:"a"}}));
  await page.addInitScript(()=>{document.cookie="bookstore_store_csrf=e2e-csrf; path=/; SameSite=Lax";});
  let cart=emptyCart();
  let customer:{customer_code:string;full_name:string;email:string;phone:string|null}|null=null;
  let emailVerified=true;
  let verificationResends=0;
  let passwordResetRequests=0;

  let customerPassword="BookHub_Test_123!";
  let addresses=options.withLegacyAddress?[legacyAddress]:[address];
  let savedCheckout:Record<string,unknown>|null=null;
  let checkoutAttempts=0;
  let paymentChecks=0;
  let currentOrderStatus=order.status;
  let currentPaymentStatus=order.payment_status;
  const tracking=options.withoutTracking?null:order.tracking;
  let currentTrackingStatus=tracking?.status||"CHO_LAY_HANG";
  let currentTrackingHistory=[...(tracking?.history||[])];
  let cancellationCalls=0;
  let completionCalls=0;
  const checkoutIdempotencyKeys:string[]=[];
  const orderList:Array<Record<string,unknown>>=[];
  await page.route(url=>new URL(url).pathname.startsWith("/api/v1/storefront"),async route=>{
    const req=route.request(),path=new URL(req.url()).pathname,method=req.method();
    const respond=(body:unknown,status=200)=>route.fulfill({status,contentType:"application/json",body:JSON.stringify(body)});
    if(path.endsWith("/chat/events"))return route.fulfill({status:204});
    if(path.endsWith("/flash-sale")&&method==="GET")return respond({items:[]});
    if(path.endsWith("/book-vote")&&method==="GET")return respond({game:null});
    if(path.endsWith("/session")&&method==="GET")return respond({ready:true,csrf_token:"e2e-csrf"});
    if(path.endsWith("/shipping/ghn/provinces")&&method==="GET")
      return respond({provinces:[{_id:1000017,name:"Đà Nẵng"},{_id:1000034,name:"Huế"}]});
    if(path.endsWith("/shipping/ghn/wards")&&method==="GET"){
      const province_id=Number(new URL(req.url()).searchParams.get("province_id"));
      if(province_id===1000017)return respond({province_id,wards:[
        {_id:1000101,name:"Phường Hải Châu"},{_id:1000102,name:"Phường Thanh Khê"},
      ]});
      if(province_id===1000034)return respond({province_id,wards:[
        {_id:1000321,name:"Phường Thuận Hóa"},{_id:1000322,name:"Xã Quảng Điền"},{_id:1000326,name:"Phường Vỹ Dạ"},
      ]});
      return respond({detail:"Mã tỉnh GHN không hợp lệ."},422);
    }
    if(path.endsWith("/genres")&&method==="GET")return respond({
      items:[{code:"TL01",name:"Công nghệ",product_count:1}],
      product_types:[
        {code:"book",name:"Sách",product_count:1},
        {code:"other",name:"Sản phẩm khác",product_count:1},
      ],
    });
    if(path.endsWith("/products")&&method==="GET"){
      return respond({items:new URL(req.url()).searchParams.get("product_type")==="other"?[otherProduct]:[product]});
    }
    if(path.endsWith("/products/sach-kiem-thu-lac-viet-sp000001")&&method==="GET")return respond({item:detail});
    if(path.endsWith("/products/bo-but-mau-lac-viet-sp000002")&&method==="GET")return respond({item:otherDetail});
    if(path.endsWith("/vouchers")&&method==="GET")return respond({revision:cart.revision,items:[]});
    if(path.endsWith("/cart")&&method==="GET")return respond(cart);
    if(path.endsWith("/auth/me")&&method==="GET")return respond({authenticated:Boolean(customer),customer});
    if(path.endsWith("/auth/profile")&&method==="PUT"){
      if(!customer)return respond({detail:"Vui lòng đăng nhập."},401);
      const profile=req.postDataJSON();
      customer={...customer,full_name:profile.full_name,phone:profile.phone};
      return respond({updated:true,customer});
    }
    if(path.endsWith("/auth/password")&&method==="PUT"){
      if(!customer)return respond({detail:"Vui lòng đăng nhập."},401);
      const body=req.postDataJSON();
      if(body.current_password!==customerPassword)
        return respond({detail:"Mật khẩu hiện tại không chính xác."},400);
      if(body.new_password.length<8||body.new_password!==body.confirm_password)
        return respond({detail:"Mật khẩu mới không hợp lệ."},422);
      if(body.new_password===customerPassword)
        return respond({detail:"Mật khẩu mới phải khác mật khẩu hiện tại."},400);
      customerPassword=body.new_password;
      return respond({updated:true,other_sessions_revoked:true});
    }
    if(path.endsWith("/addresses")&&method==="GET")return respond({items:customer?addresses:[]});
    if(path.endsWith("/addresses")&&method==="POST"){
      const body=req.postDataJSON();
      const commune=savedCommune(body);
      if(!commune)return respond({detail:"Mã phường/xã không hợp lệ."},422);
      const created={...body,address_id:2,province:"Đà Nẵng",commune:commune.name,
        requires_update:false,
        is_default:addresses.length===0||body.is_default};
      addresses=created.is_default?[...addresses.map(x=>({...x,is_default:false})),created]:[...addresses,created];
      return respond({item:created},201);
    }
    if(/\/addresses\/\d+$/.test(path)&&method==="PUT"){
      const id=Number(path.split("/").pop()),body=req.postDataJSON();
      const commune=savedCommune(body);
      if(!commune)return respond({detail:"Mã phường/xã không hợp lệ."},422);
      const item={...body,address_id:id,province:"Đà Nẵng",commune:commune.name,
        requires_update:false};
      addresses=addresses.map(x=>x.address_id===id?item:x);return respond({item});
    }
    if(/\/addresses\/\d+\/default$/.test(path)&&method==="POST"){
      const id=Number(path.split("/").at(-2));addresses=addresses.map(x=>({...x,is_default:x.address_id===id}));
      return respond({updated:true,address_id:id});
    }
    if(/\/addresses\/\d+$/.test(path)&&method==="DELETE"){
      const id=Number(path.split("/").pop());addresses=addresses.filter(x=>x.address_id!==id);
      if(addresses.length&&!addresses.some(x=>x.is_default))addresses[0]={...addresses[0],is_default:true};
      return respond({deleted:true,address_id:id});
    }
    if(path.endsWith("/cart/items")&&method==="POST"){cart=fullCart((cart.items[0]?.quantity||0)+req.postDataJSON().quantity);return respond(cart);}
    if(/\/cart\/items\/[^/]+$/.test(path)&&method==="PATCH"){cart=fullCart(req.postDataJSON().quantity);return respond(cart);}
    if(/\/cart\/items\/[^/]+$/.test(path)&&method==="DELETE"){cart=emptyCart();return respond(cart);}
    if(path.endsWith("/auth/login")&&method==="POST"){
      if(!emailVerified)return respond({detail:"Vui lòng xác minh email trước khi đăng nhập."},403);
      customer={customer_code:"KH000001",full_name:"Nguyễn An",email:"an@example.test",phone:"0912345678"};
      cart=fullCart(2);return respond({authenticated:true,customer});
    }
    if(path.endsWith("/auth/register")&&method==="POST"){
      if(options.invalidRegistration){
        return respond({detail:[{
          type:"string_pattern_mismatch",loc:["body","phone"],
          msg:"String should match pattern",
        }]},422);
      }
      if(options.existingUnverifiedEmail){
        return respond({
          detail:"Email này đã có tài khoản nhưng chưa được xác minh. Hệ thống không tạo tài khoản mới và không thay đổi mật khẩu bạn đã đăng ký. Đã gửi một liên kết xác minh mới đến hộp thư của bạn.",
        },409);
      }
      emailVerified=false;customer=null;
      return respond({
        registered:true,verification_required:true,email_sent:!options.emailDeliveryFailed,
        message:options.emailDeliveryFailed
          ?"Tài khoản đã được tạo thành công. Tuy nhiên, email xác minh chưa gửi được. Tài khoản chưa bị mất và bạn không cần đăng ký lại; hãy dùng nút Gửi lại email xác minh sau hoặc liên hệ quản trị viên."
          :"Tài khoản đã được tạo thành công. Hệ thống đã gửi email xác minh. Hãy kiểm tra Inbox và Spam/Junk; bạn cần xác minh email trước khi đăng nhập. Liên kết chỉ có hiệu lực 30 phút và dùng một lần.",
      },201);
    }
    if(path.endsWith("/auth/verification/resend")&&method==="POST"){
      verificationResends+=1;
      return respond({accepted:true,message:"Yêu cầu gửi lại email xác minh đã được tiếp nhận. Nếu tài khoản đang chờ xác minh, hệ thống sẽ gửi liên kết mới đến email đã đăng ký. Hãy kiểm tra Inbox và Spam/Junk; liên kết mới có hiệu lực 30 phút và thay thế liên kết cũ."});
    }
    if(path.endsWith("/auth/verify-email")&&method==="POST"){
      emailVerified=true;
      return respond({verified:true});
    }
    if(path.endsWith("/auth/password/forgot")&&method==="POST"){
      passwordResetRequests+=1;
      return respond({accepted:true,message:"Yêu cầu đã được tiếp nhận. Nếu email thuộc tài khoản hợp lệ, hướng dẫn sẽ được gửi đến hộp thư. Hãy kiểm tra Inbox và Spam/Junk; liên kết có hiệu lực 30 phút và chỉ dùng một lần. Vì lý do bảo mật, hệ thống không tiết lộ email có tồn tại trong hệ thống hay không."});
    }
    if(path.endsWith("/auth/password/reset")&&method==="POST"){
      const b=req.postDataJSON();
      if(b.new_password.length<8||b.new_password!==b.confirm_password)
        return respond({detail:"Mật khẩu mới không hợp lệ."},422);
      customerPassword=b.new_password;customer=null;
      return respond({reset:true,sessions_revoked:true});
    }
    if(path.endsWith("/auth/logout")&&method==="POST"){customer=null;cart=emptyCart();return respond({authenticated:false});}
    if(path.endsWith("/payments/123")&&method==="GET"){
      paymentChecks+=1;
      if(currentPaymentStatus==="CHO_HOAN_TIEN"){
        return respond({transaction_ref:123,order_code:order.order_code,status:"processing",payment_status:currentPaymentStatus});
      }
      const confirmed=paymentChecks>=2;
      return respond({
        transaction_ref:123,order_code:order.order_code,
        status:confirmed?"success":"processing",
        payment_status:confirmed?"THANH_CONG":"CHO_THANH_TOAN",
      });
    }
    if(path.endsWith("/orders")&&method==="GET"){
      const url=new URL(req.url());
      const status=url.searchParams.get("status")||"";
      const keyword=(url.searchParams.get("keyword")||"").trim().toUpperCase();
      const limit=Number(url.searchParams.get("limit")||20);
      const offset=Number(url.searchParams.get("offset")||0);
      const channel=url.searchParams.get("channel")||"all";
      const filtered=orderList.filter(item=>
        (channel==="all"||(item.channel||"online")===channel)&&
        (!status||item.status===status)&&
        (!keyword||String(item.order_code||"").toUpperCase().includes(keyword))
      );
      return respond({
        items:filtered.slice(offset,offset+limit),
        total:filtered.length,
        limit,
        offset,
      });
    }
    if(path.endsWith("/orders/"+order.order_code+"/complete")&&method==="POST"){
      completionCalls+=1;
      if(currentOrderStatus==="DA_HOAN_TAT")
        return respond({completed:true,already_completed:true,order_code:order.order_code,status:"DA_HOAN_TAT"});
      if(currentOrderStatus!=="DA_GIAO")
        return respond({detail:"Chỉ có thể hoàn tất đơn sau khi giao thành công."},409);
      currentOrderStatus="DA_HOAN_TAT";
      return respond({completed:true,already_completed:false,order_code:order.order_code,status:currentOrderStatus});
    }
    if(path.endsWith("/orders/"+order.order_code+"/cancel")&&method==="POST"){
      cancellationCalls+=1;
      if(!["CHO_XAC_NHAN","DA_XAC_NHAN"].includes(currentOrderStatus)||currentPaymentStatus!=="COD_CHO_THU")
        return respond({detail:"Chỉ có thể tự hủy đơn COD đang chờ xác nhận hoặc đã xác nhận khi kho chưa bắt đầu chuẩn bị."},409);
      currentOrderStatus="DA_HUY";
      currentPaymentStatus="THAT_BAI";
      return respond({cancelled:true,order_code:order.order_code,previous_status:"CHO_XAC_NHAN",status:currentOrderStatus,payment_status:currentPaymentStatus});
    }
    if(path.endsWith("/shipping/ghn/quote")&&method==="POST"){
      return respond({quote:"quote-"+req.postDataJSON().cart_revision,shipping_fee:21800,
        total:cart.subtotal+21800,weight:450});
    }
    if(path.endsWith("/orders")&&method==="POST"){
      savedCheckout=req.postDataJSON();
      checkoutIdempotencyKeys.push(req.headers()["idempotency-key"]||"");
      checkoutAttempts+=1;
      if(checkoutAttempts===1&&options.staleCart){
        const next=fullCart();
        next.revision="b".repeat(64);
        Object.assign(next.items[0],{product_code:otherProduct.product_code,name:otherProduct.name,url:otherProduct.url});
        cart=next;
        return respond({detail:"Giỏ hàng đã thay đổi. Hãy kiểm tra lại."},409);
      }
      if(checkoutAttempts===1)return respond({detail:"Temporary checkout failure"},503);
      cart=emptyCart();return respond({created:true,order_code:order.order_code,total:order.total,payment_method:"COD"},201);
    }
    if(path.endsWith("/orders/lookup")&&method==="POST"){
      const b=req.postDataJSON();return b.order_code===order.order_code&&b.receiver_phone===order.receiver.phone?
        respond({item:{...order,tracking}}):respond({detail:"Không tìm thấy đơn hàng."},404);
    }
    if(path.endsWith("/orders/"+order.order_code)&&method==="GET")return respond({
      ...order,status:currentOrderStatus,payment_status:currentPaymentStatus,
      tracking:tracking?{
        ...tracking,
        status:currentTrackingStatus,
        history:currentTrackingHistory,
      }:null,
      status_history:currentOrderStatus==="DA_HUY"
        ? [...order.status_history,{previous_status:"CHO_XAC_NHAN",status:"DA_HUY",source:"KHACH_HANG",updated_by:"KH000001",note:"Khách hàng tự hủy đơn.",created_at:"2026-12-14T08:30:00"}]
        : order.status_history,
    });
    return respond({detail:"Not found"},404);
  });
  return {
    getCheckout:()=>savedCheckout,
    getCart:()=>cart,
    getCheckoutIdempotencyKeys:()=>checkoutIdempotencyKeys,
    getPaymentChecks:()=>paymentChecks,
    getVerificationResends:()=>verificationResends,
    getPasswordResetRequests:()=>passwordResetRequests,
    getCancellationCalls:()=>cancellationCalls,
    getCompletionCalls:()=>completionCalls,
    getAddresses:()=>addresses,
    setOrderState:(status:string,paymentStatus:string)=>{currentOrderStatus=status;currentPaymentStatus=paymentStatus;},
    setTrackingState:(status:string,description:string)=>{
      currentTrackingStatus=status;
      currentTrackingHistory=[...currentTrackingHistory,{
        status,description,location:"Hải Châu",created_at:"2026-12-14T18:00:00Z",
      }];
    },
    setOrderList:(items:unknown[])=>{orderList.splice(0,orderList.length,...items as Array<Record<string,unknown>>);},
  };
}

test("catalog and product detail fit mobile without popup",async({page})=>{
  await mockApi(page);await page.setViewportSize({width:390,height:844});await page.goto("/");
  await expect(page.getByRole("heading",{name:"Sản phẩm nổi bật"})).toBeVisible();
  await expect(page.getByRole("link",{name:product.name})).toHaveAttribute("href",product.url);
  await expect(page.getByRole("button",{name:/thêm.*giỏ/i})).toHaveCount(0);
  const fits=await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth);expect(fits).toBeTruthy();
  await page.getByRole("link",{name:"Sách kiểm thử Lạc Việt"}).click();
  await expect(page).toHaveURL(/\/products\/sach-kiem-thu-lac-viet-sp000001$/);
  await expect(page.getByText("9786040000001")).toBeVisible();
});

test("quantity entry respects stock and cart edits commit once without deleting on clear", async ({page}) => {
  const state=await mockApi(page);
  const edits:number[]=[];
  page.on("request",request=>{
    if(request.method()==="PATCH"&&request.url().includes("/cart/items/")) edits.push(request.postDataJSON().quantity);
  });
  await page.setViewportSize({width:320,height:740});
  await page.goto(product.url);
  const quantity=page.getByRole("spinbutton",{name:"Số lượng sản phẩm"});
  const plus=page.getByRole("button",{name:"Tăng số lượng sản phẩm"});
  await expect(page.getByRole("button",{name:"Giảm số lượng sản phẩm"})).toBeDisabled();
  await quantity.fill("99");
  await expect(quantity).toHaveValue("8");
  await expect(plus).toBeDisabled();
  await quantity.fill("2");
  await plus.click();
  await expect(quantity).toHaveValue("3");
  await page.getByRole("button",{name:"Thêm vào giỏ hàng"}).click();
  await expect(quantity).toHaveAttribute("max","5");
  expect(state.getCart().item_count).toBe(3);
  await expect(page.locator(".product-detail-info")).not.toContainText("Xem giỏ hàng");
  await expect(page.locator(".shop-cart-link")).toHaveAccessibleName("Giỏ hàng (3)");
  await page.locator(".shop-cart-link").click();
  const input=page.getByRole("spinbutton",{name:"Số lượng "+product.name});
  await input.fill("");
  await input.blur();
  await expect(input).toHaveValue("3");
  expect(edits).toEqual([]);
  await input.fill("7");
  await input.press("Enter");
  await expect(input).toHaveValue("7");
  await expect(page.locator(".cart-line-total")).toContainText("1.050.000");
  await input.fill("4");
  await page.getByRole("button",{name:"Tăng số lượng "+product.name}).click();
  await expect(input).toHaveValue("5");
  await page.getByRole("button",{name:"Giảm số lượng "+product.name}).click();
  await expect(input).toHaveValue("4");
  await input.fill("99");
  await input.blur();
  await expect(input).toHaveValue("8");
  await expect(page.getByRole("button",{name:"Tăng số lượng "+product.name})).toBeDisabled();
  expect(edits).toEqual([7,5,4,8]);
  for(const width of [320,390,768,1024,1051,1366]){
    await page.setViewportSize({width,height:844});
    const fits=await page.locator(".cart-line").evaluate(line=>{
      const bounds=line.getBoundingClientRect();
      const children=Array.from(line.children,el=>el.getBoundingClientRect());
      return children.every((r,i)=>r.left>=bounds.left-1&&r.right<=bounds.right+1&&
        children.slice(i+1).every(other=>r.right<=other.left||r.left>=other.right||r.bottom<=other.top||r.top>=other.bottom));
    });
    expect(fits).toBe(true);
  }
  await page.getByRole("button",{name:"Xóa "+product.name}).click();
  await expect(page.getByText("Giỏ hàng đang trống")).toBeVisible();
});

test("product and cart quantities can exceed 50 up to the available stock",async({page})=>{
  await mockApi(page);
  const stock=120;
  const cart=fullCart(15);
  cart.items[0].available_quantity=stock;
  await page.route("**/storefront"+product.url,route=>route.fulfill({json:{item:{...detail,stock_quantity:stock}}}));
  await page.route("**/storefront/cart",route=>route.fulfill({json:cart}));
  await page.route("**/storefront/cart/items**",route=>{
    const request=route.request();
    const quantity=request.postDataJSON().quantity+(request.method()==="POST"?cart.item_count:0);
    Object.assign(cart,fullCart(quantity));
    cart.items[0].available_quantity=stock;
    return route.fulfill({json:cart});
  });
  await page.goto(product.url);
  const amount=page.getByRole("spinbutton",{name:"Số lượng sản phẩm"});
  await expect(page.locator(".product-detail-quantity>span")).toHaveText("Số lượng");
  await expect(amount).toHaveAttribute("max","105");
  await expect(page.locator('.product-detail-info a[href="/cart"]')).toHaveCount(0);
  await amount.fill("75");
  await page.getByRole("button",{name:"Thêm vào giỏ hàng"}).click();
  await expect(amount).toHaveAttribute("max","30");
  await page.locator(".shop-cart-link").click();
  const line=page.getByRole("spinbutton",{name:"Số lượng "+product.name});
  await expect(line).toHaveValue("90");
  await expect(line).toHaveAttribute("max","120");
  await line.fill("121");
  await line.press("Enter");
  await expect(line).toHaveValue("120");
  await expect.poll(()=>cart.item_count).toBe(120);
  await page.goto(product.url);
  await expect(page.getByText("Bạn đã thêm hết số hàng còn lại vào giỏ.")).toBeVisible();
  await expect(page.getByRole("button",{name:"Thêm vào giỏ hàng"})).toHaveCount(0);
});

test("non-book products use generic attributes instead of book metadata",async({page})=>{
  await mockApi(page);
  await page.setViewportSize({width:1280,height:900});
  await page.goto("/?type=other");
  await expect(page.getByRole("heading",{name:"Sản phẩm khác"})).toBeVisible();
  await page.getByRole("link",{name:"Bộ bút màu Lạc Việt"}).click();
  await expect(page.getByRole("heading",{name:"Bộ bút màu Lạc Việt"})).toBeVisible();
  await expect(page.getByText("Thương hiệu: Lạc Việt")).toBeVisible();
  await expect(page.getByText("Đơn vị tính")).toBeVisible();
  await expect(page.getByText("01/01/2026",{exact:true})).toBeVisible();
  await expect(page.getByText("ISBN")).toHaveCount(0);
  await expect(page.getByText("Nhà xuất bản")).toHaveCount(0);
});

async function fillRecipient(page:import("@playwright/test").Page,withStreet=true){
  await page.getByLabel("Họ và tên người nhận").fill("Nguyễn An");
  await page.getByLabel("Số điện thoại").fill("0912345678");
  await page.getByLabel("Tỉnh / Thành phố").selectOption({label:"Đà Nẵng"});
  await page.getByLabel("Phường / Xã / Đặc khu").selectOption({label:"Phường Hải Châu"});
  if(withStreet)await page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà").fill("12 Nguyễn Văn Linh");
}

test("a changed basket at the same total requires review before placing a new order",async({page})=>{
  const state=await mockApi(page,{staleCart:true});
  await page.goto("/");
  await page.getByRole("link",{name:product.name,exact:true}).click();
  await page.getByRole("button",{name:"Thêm vào giỏ hàng"}).click();
  await expect(page.getByRole("status")).toContainText("Đã thêm sản phẩm");
  await page.locator(".shop-header-action.shop-cart-link").click();
  await page.getByRole("link",{name:/Tiến hành thanh toán/}).click();
  await fillRecipient(page);
  const submit=page.getByRole("button",{name:"Đặt hàng"});
  await submit.click();
  await expect(page.locator(".shop-inline-error")).toContainText("Giỏ hàng đã thay đổi");
  await expect(page.locator(".checkout-product-info")).toContainText(otherProduct.name);
  await expect(submit).toBeDisabled();
  await expect(page.locator(".checkout-total-final")).toContainText("—");
  await expect(page.locator(".checkout-total-final")).toContainText(/171[.,]800/);
  expect(state.getCheckoutIdempotencyKeys()).toHaveLength(1);
  expect(state.getCheckout()).toMatchObject({cart_revision:"a".repeat(64)});
  await submit.click();
  await expect(page).toHaveURL(/\/orders\/DH000001$/);
  expect(state.getCheckout()).toMatchObject({cart_revision:"b".repeat(64),expected_total:171800,ghn_quote:"quote-"+"b".repeat(64)});
  const keys=state.getCheckoutIdempotencyKeys();
  expect(keys).toHaveLength(2);
  expect(keys[1]).not.toBe(keys[0]);
});

test("cart and COD checkout work as separate pages",async({page})=>{
  const apiState=await mockApi(page);await page.goto("/");
  await page.getByRole("link",{name:product.name,exact:true}).click();
  await page.getByRole("button",{name:"Thêm vào giỏ hàng"}).click();
  await expect(page.getByRole("status")).toContainText("Đã thêm sản phẩm");
  await page.locator(".shop-header-action.shop-cart-link").click();
  await expect(page).toHaveURL(/\/cart$/);
  await page.getByRole("link",{name:/Tiến hành thanh toán/}).click();
  await expect(page).toHaveURL(/\/checkout$/);
  await expect(page.getByRole("heading",{name:"Địa chỉ nhận hàng"})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Sản phẩm"})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Giao Hàng Nhanh (GHN)"})).toBeVisible();
  await expect(page.getByText("Đội giao hàng Lạc Việt")).toHaveCount(0);
  await expect(page.getByRole("columnheader",{name:"Đơn giá"})).toBeVisible();
  await expect(page.locator(".checkout-total-breakdown")).toContainText("Chưa có báo giá");
  await fillRecipient(page);
  await expect(page.locator(".checkout-total-final")).toContainText(/171[.,]800/);
  await expect(page.locator(".checkout-total-breakdown")).toContainText(/21[.,]800/);
  await expect(page.locator(".checkout-delivery-title.quoted")).toContainText(/21[.,]800/);
  await page.getByRole("button",{name:"Đặt hàng"}).click();
  await expect(page.locator(".shop-inline-error")).toContainText("Temporary checkout failure");
  const retry=await page.evaluate(()=>sessionStorage.getItem("lacviet.checkout.idempotency"));
  expect(retry).toBeTruthy();
  expect(retry).not.toContain(address.phone);
  expect(retry).not.toContain(address.address_detail);
  await page.getByRole("button",{name:"Đặt hàng"}).click();
  await expect(page.getByRole("heading",{name:"Đơn hàng DH000001"})).toBeVisible();
  expect(apiState.getCheckout()).toMatchObject({
    receiver_name:"Nguyễn An",receiver_email:null,expected_total:171800,shipping_method:"GHN",payment_method:"COD",province_id:1000017,ward_id:1000101,
  });
  expect(apiState.getCheckoutIdempotencyKeys()).toHaveLength(2);
  expect(apiState.getCheckoutIdempotencyKeys()[0]).toBe(apiState.getCheckoutIdempotencyKeys()[1]);
});

test("customer login reloads the account cart and can manage addresses",async({page})=>{
  const state=await mockApi(page);await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page.getByText("Giỏ hàng của tài khoản đã được tải.")).toBeVisible();
  await page.locator(".shop-header-action.shop-cart-link").click();
  await expect(page.getByText("Sách kiểm thử Lạc Việt")).toBeVisible();
  await page.goto("/account/addresses");
  await expect(page.getByText("12 Nguyễn Văn Linh")).toBeVisible();
  await page.getByRole("button",{name:/Thêm địa chỉ/}).click();
  await expect(page.getByLabel("Ghi chú")).toHaveCount(0);
  await page.getByLabel("Tỉnh / Thành phố").selectOption({label:"Đà Nẵng"});
  await page.getByLabel("Phường / Xã / Đặc khu").selectOption({label:"Phường Thanh Khê"});
  await page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà").last().fill("88 Lê Lợi");
  await page.getByRole("button",{name:/Lưu địa chỉ/}).click();
  await expect(page.getByText("88 Lê Lợi")).toBeVisible();
  await page.goto("/checkout");
  const message=page.getByLabel("Lời nhắn cho nhà sách");
  await expect(message).toHaveValue("");
  await message.fill("Giao giờ hành chính");
  await page.locator(".checkout-address").filter({hasText:"88 Lê Lợi"}).click();
  const street=page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà");
  const edit=page.getByRole("button",{name:"Chỉnh sửa",exact:true});
  const order=page.getByRole("button",{name:"Đặt hàng",exact:true});
  await expect(street).toHaveCount(0);
  await expect(page.locator(".checkout-address.selected")).toContainText("88 Lê Lợi");
  await expect(order).toBeEnabled();
  await edit.click();
  await expect(street).toHaveValue("88 Lê Lợi");
  await street.fill("Địa chỉ chưa lưu");
  await expect(order).toBeDisabled();
  await page.getByRole("button",{name:"Hủy",exact:true}).click();
  await expect(page.locator(".checkout-address.selected")).toContainText("88 Lê Lợi");
  await edit.click();
  await expect(street).toHaveValue("88 Lê Lợi");
  await page.getByLabel("Tên người nhận").fill("Nguyễn Bình");
  await page.getByLabel("Phường / Xã / Đặc khu").selectOption("1000101");
  await street.fill("99 Lê Lợi");
  await page.route("**/storefront/addresses/2",r=>r.fulfill({status:409,json:{detail:"Địa chỉ đã có trong sổ."}}),{times:1});
  const save=page.getByRole("button",{name:"Lưu địa chỉ"});
  await save.click();
  await expect(page.locator(".address-editor")).toContainText("Địa chỉ đã có trong sổ.");
  await expect(street).toHaveValue("99 Lê Lợi");
  await expect(order).toBeDisabled();
  await street.fill("100 Lê Lợi");
  const quote=page.waitForRequest(r=>r.url().endsWith("/ghn/quote")&&r.postDataJSON().address_detail==="100 Lê Lợi");
  await save.click();
  await expect(street).toHaveCount(0);
  await expect(page.locator(".checkout-address.selected")).toContainText("100 Lê Lợi, Phường Hải Châu");
  expect((await quote).postDataJSON()).toMatchObject({ward_id:1000101,province_id:1000017});
  expect(state.getAddresses()).toHaveLength(2);
  expect(state.getAddresses()[1]).toMatchObject({address_id:2,full_name:"Nguyễn Bình",address_detail:"100 Lê Lợi"});
  await expect(message).toHaveValue("Giao giờ hành chính");
  expect(state.getCheckout()).toBeNull();
  await order.click();
  await expect.poll(()=>state.getCheckout()).toMatchObject({receiver_name:"Nguyễn Bình",receiver_email:"an@example.test",
    address_detail:"100 Lê Lợi",ward_id:1000101,save_address:false,note:"Giao giờ hành chính"});
});

test("an address from another GHN environment requires confirmation",async({page})=>{
  const apiState=await mockApi(page,{withLegacyAddress:true});
  const addressReads:string[]=[];
  page.on("request",request=>{
    if(request.method()==="GET"&&new URL(request.url()).pathname==="/api/v1/storefront/addresses"){
      addressReads.push(new URL(request.frame().url()).pathname);
    }
  });
  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page.getByText("Giỏ hàng của tài khoản đã được tải.")).toBeVisible();
  expect(addressReads).toEqual([]);
  await page.goto("/account/addresses");
  await expect(page.locator(".saved-address-main .address-legacy-warning")).toContainText("xác nhận lại theo danh mục GHN");
  expect(addressReads).toEqual(["/account/addresses"]);
  await page.getByRole("button",{name:/Sửa/}).click();
  await expect(page.locator(".address-editor .address-legacy-warning")).toContainText("Phường Hải Châu");
  await expect(page.getByLabel("Ghi chú")).toHaveCount(0);
  await page.getByLabel("Tỉnh / Thành phố").last().selectOption("1000017");
  await page.getByLabel("Phường / Xã / Đặc khu").last().selectOption("1000101");
  await page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà").last().fill("99 Nguyễn Văn Linh");
  await page.getByRole("button",{name:/Lưu địa chỉ/}).click();
  await expect(page.locator(".saved-address-main")).toContainText("99 Nguyễn Văn Linh");
  await expect(page.locator(".saved-address-main .address-legacy-warning")).toHaveCount(0);
  expect(addressReads).toEqual(["/account/addresses","/account/addresses"]);
  expect(apiState.getAddresses()[0]).toMatchObject({
    province_id:1000017,ward_id:1000101,commune:"Phường Hải Châu",requires_update:false,
  });
});

test("customer can update their profile name and phone",async({page})=>{
  await mockApi(page);await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page.getByRole("heading",{name:"Thông tin tài khoản"})).toBeVisible();
  await page.getByLabel("Họ và tên").fill("Nguyễn Bình");
  await page.getByLabel("Số điện thoại").fill("0987654321");
  await page.getByRole("button",{name:"Lưu thông tin"}).click();
  await expect(page.locator(".account-profile-data")).toContainText("an@example.test");
  await expect(page.locator(".account-profile")).toContainText("Nguyễn Bình");
  await expect(page.getByText("Đã cập nhật thông tin tài khoản.")).toBeVisible();
});

test("password visibility is local to the current sign-in or registration form",async({page})=>{
  await mockApi(page);
  await page.setViewportSize({width:360,height:800});
  await page.goto("/account");
  const card=page.locator(".auth-card");
  const password=card.getByLabel("Mật khẩu");
  await card.getByLabel("Email").fill("an@example.test");
  await password.fill("Example_123!");
  await expect(password).toHaveAttribute("type","password");
  await expect(password).toHaveAttribute("autocomplete","current-password");
  await card.getByRole("button",{name:"Hiện mật khẩu"}).click();
  await expect(password).toHaveAttribute("type","text");
  await expect(password).toHaveValue("Example_123!");
  await card.getByRole("button",{name:"Tạo tài khoản"}).click();
  await expect(password).toHaveAttribute("type","password");
  await expect(password).toHaveAttribute("autocomplete","new-password");
  await card.getByRole("button",{name:"Hiện mật khẩu"}).click();
  await card.getByRole("button",{name:"Ẩn mật khẩu"}).click();
  await expect(password).toHaveAttribute("type","password");
  expect(await card.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
});

test("customer can change password and sees other sessions signed out",async({page})=>{
  await mockApi(page);await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page.getByRole("heading",{name:"Đổi mật khẩu"})).toBeVisible();
  await page.getByLabel("Mật khẩu hiện tại").fill("BookHub_Test_123!");
  await page.locator(".account-password-form input[type=password]").nth(1).fill("Passw0rd");
  await page.getByLabel("Xác nhận mật khẩu mới").fill("Passw0rd");
  const form=page.locator(".account-password-form");
  await expect(form.getByRole("button",{name:"Hiện mật khẩu"})).toHaveCount(3);
  await form.getByRole("button",{name:"Hiện mật khẩu"}).first().click();
  await expect(page.getByLabel("Mật khẩu hiện tại")).toHaveAttribute("type","text");
  await expect(form.locator('input[type="password"]')).toHaveCount(2);
  await page.getByRole("button",{name:"Đổi mật khẩu"}).click();
  await expect(page.locator(".account-password-feedback")).toHaveAttribute("role","status");
  await expect(page.locator(".account-password-feedback")).toContainText("Đổi mật khẩu thành công.");
  await expect(page.locator(".account-password-feedback")).toContainText("phiên đăng nhập hiện tại vẫn được giữ");
  await expect(page.getByLabel("Mật khẩu hiện tại")).toHaveValue("");
  await expect(form.locator('input[type="password"]')).toHaveCount(3);
  await expect(page.locator(".account-password-form input[type=password]").nth(1)).toHaveValue("");
});

test("customer cannot change password with an incorrect current password",async({page})=>{
  await mockApi(page);await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await page.getByLabel("Mật khẩu hiện tại").fill("WrongPassword_123!");
  await page.locator(".account-password-form input[type=password]").nth(1).fill("BookHub_New_456!");
  await page.getByLabel("Xác nhận mật khẩu mới").fill("BookHub_New_456!");
  await page.getByRole("button",{name:"Đổi mật khẩu"}).click();
  await expect(page.getByRole("alert")).toContainText("Mật khẩu hiện tại không chính xác.");
});

test("customer sees an inline warning when the new password confirmation does not match",async({page})=>{
  await mockApi(page);await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await page.getByLabel("Mật khẩu hiện tại").fill("BookHub_Test_123!");
  await page.locator(".account-password-form input[type=password]").nth(1).fill("BookHub_New_456!");
  await page.getByLabel("Xác nhận mật khẩu mới").fill("Different_456!");
  await page.getByRole("button",{name:"Đổi mật khẩu"}).click();
  await expect(page.locator(".account-password-feedback[role=alert]")).toContainText("Mật khẩu mới và xác nhận mật khẩu không khớp.");
});

test("guest can look up an order and view its shipment timeline",async({page})=>{
  await mockApi(page);await page.goto("/orders/lookup");
  await page.getByLabel("Mã đơn hàng").fill("DH000001");
  await page.getByLabel("Số điện thoại nhận hàng").fill("0912345678");
  await page.getByRole("button",{name:"Tra cứu đơn hàng"}).click();
  await expect(page.getByRole("heading",{name:"Địa chỉ nhận hàng"})).toBeVisible();
  await expect(page.getByText("DH000001")).toBeVisible();
  await expect(page.locator(".order-delivery-panel")).toBeVisible();
  await expect(page.getByText("Đội giao hàng Lạc Việt")).toBeVisible();
  await expect(page.getByText("Mã vận đơn: LV-000001")).toBeVisible();
  await expect(page.getByText("Đơn hàng đang trên đường giao")).toBeVisible();
  const timeline=page.locator(".delivery-timeline-event");
  await expect(timeline).toHaveCount(3);
  await expect(timeline.nth(0)).toContainText("00:00 15-12-2026");
  await expect(timeline.nth(1)).toContainText("23:00 14-12-2026");
  await expect(timeline.nth(2)).toContainText("22:00 14-12-2026");
  await expect(page.getByText("12 Nguyễn Văn Linh, Phường Hải Châu, Đà Nẵng",{exact:true})).toBeVisible();
});


test("customer order history shows pickup once and keeps each shipment step after refresh",async({page})=>{
  const state=await mockApi(page);
  const pickup="Đã lấy hàng thành công";
  const prepared={previous_status:"DA_XAC_NHAN",status:"DANG_CHUAN_BI",source:"NHAN_VIEN",
    updated_by:null,note:null,created_at:"2026-12-18T06:46:59Z"};
  const inTransit={...prepared,previous_status:"DANG_CHUAN_BI",status:"DANG_GIAO",created_at:"2026-12-18T06:48:58.030Z"};
  const picked={status:"DA_LAY_HANG",description:null,location:"BookHub · thủ công (staging)",created_at:"2026-12-18T06:48:58Z"};
  const tracking={...order.tracking,carrier:"GHN",ghn_status:"ready_to_pick",status:picked.status,history:[picked]};
  const item={...order,order_code:"DH0123456789ABCDEF0123",status:"DANG_GIAO",status_history:[prepared,inTransit],tracking};
  state.setOrderList([{order_code:item.order_code,created_at:item.created_at,status:item.status,total:item.total,
    payment_status:item.payment_status,payment_method:item.payment_method,line_count:1,
    carrier:tracking.carrier,tracking_code:tracking.tracking_code,tracking_url:null,
    shipment_status:tracking.status,ghn_status:tracking.ghn_status,items:order.items}]);
  await page.route("**/storefront/orders/"+item.order_code,route=>route.fulfill({json:item}));
  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await page.locator(".account-shortcuts a").nth(1).click();
  const card=page.locator(".purchase-card");
  await expect(card.locator(".purchase-state strong")).toHaveText([pickup]);
  await page.setViewportSize({width:768,height:844});
  await expect(card.getByRole("link",{name:"Xem chi tiết"})).toBeInViewport({ratio:1});
  await page.setViewportSize({width:390,height:844});
  await expect(card.locator(".purchase-state strong")).toHaveText([pickup]);
  await card.getByRole("link",{name:"Xem chi tiết"}).click();
  const heading=page.locator(".order-detail-heading .status-pill");
  const steps=page.locator(".delivery-event-content b");
  await expect(steps).toHaveText([pickup,"Đang chuẩn bị"]);
  await expect(heading).toHaveText(pickup);

  tracking.status="DANG_LUU_KHO";
  tracking.history.push({...picked,status:tracking.status,created_at:"2026-12-18T06:49:22Z"});
  await page.getByRole("button",{name:"Làm mới hành trình"}).click();
  await expect(steps).toHaveText(["Đang lưu kho",pickup,"Đang chuẩn bị"]);
  await expect(heading).toHaveText("Đang lưu kho");

  tracking.status="DANG_GIAO";
  tracking.history.push({...picked,status:tracking.status,created_at:"2026-12-18T06:49:29Z"});
  await page.getByRole("button",{name:"Làm mới hành trình"}).click();
  await expect(steps).toHaveText(["Đang vận chuyển","Đang lưu kho",pickup,"Đang chuẩn bị"]);
  await expect(heading).toHaveText("Đang giao");
});

test("guest lookup shows pickup once when GHN updates the order and shipment together",async({page})=>{
  await mockApi(page);
  const created_at="2026-12-18T06:48:58Z";
  const description="GHN · Đã lấy hàng";
  const item={...order,status:"DANG_GIAO",status_history:[...order.status_history,
    {previous_status:"DANG_CHUAN_BI",status:"DANG_GIAO",source:"HE_THONG",updated_by:null,note:description,created_at}],
    tracking:{...order.tracking,carrier:"GHN",ghn_status:"picked",status:"DA_LAY_HANG",history:[
      {status:"DA_LAY_HANG",description,location:"Đà Nẵng",created_at},
    ]}};
  await page.route("**/storefront/orders/lookup",route=>route.fulfill({json:{item}}));
  await page.goto("/orders/lookup");
  await page.getByLabel("Mã đơn hàng").fill(order.order_code);
  await page.getByLabel("Số điện thoại nhận hàng").fill(order.receiver.phone);
  await page.getByRole("button",{name:"Tra cứu đơn hàng"}).click();
  await expect(page.locator(".delivery-event-content b")).toHaveText(["Đã lấy hàng thành công","Chờ xác nhận"]);
  await expect(page.locator(".order-detail-heading .status-pill")).toHaveText("Đã lấy hàng thành công");
  await expect(page.getByText(description,{exact:true})).toHaveCount(1);
  await expect(page.locator(".delivery-event-content small")).toHaveText("Đà Nẵng");
});

test("order history keeps the order milestone without tracking and shows delivery only once",async({page})=>{
  await mockApi(page);
  const sent={previous_status:"DANG_CHUAN_BI",status:"DANG_GIAO",source:"NHAN_VIEN",
    updated_by:null,note:null,created_at:"2026-12-14T16:00:00Z"};
  const item={...order,status:sent.status,status_history:[sent],tracking:null};
  await page.route("**/storefront/orders/DH000001",route=>route.fulfill({json:item}));
  await page.goto("/orders/DH000001");
  const steps=page.locator(".delivery-event-content b");
  await expect(steps).toHaveText(["Đang giao"]);
  await expect(page.locator(".order-detail-heading .status-pill")).toHaveText("Đang giao");

  const delivered={...sent,previous_status:sent.status,status:"DA_GIAO",created_at:"2026-12-14T18:00:00Z"};
  const shipment={status:"GIAO_THANH_CONG",description:null,location:null,created_at:delivered.created_at};
  const updated={...item,status:delivered.status,status_history:[sent,delivered],
    tracking:{...order.tracking,status:shipment.status,history:[...order.tracking.history,shipment]}};
  await page.route("**/storefront/orders/DH000001",route=>route.fulfill({json:updated}));
  await page.getByRole("button",{name:"Làm mới hành trình"}).click();
  await expect(steps).toHaveText(["Đã giao","Đang vận chuyển","Đã lấy hàng thành công"]);
  await expect(page.locator(".order-detail-heading .status-pill")).toHaveText("Đã giao");
});

test("pending cancellation stays private until the order is cancelled", async ({ page }) => {
  await mockApi(page);
  const reason = "Chưa được công bố cho khách.";
  const pending = { ...order, status: "DANG_CHUAN_BI", cancellation_reason: reason,
    tracking: { ...order.tracking, carrier: "GHN", status: "CHO_LAY_HANG", ghn_status: "ready_to_pick", history: [] } };
  await page.route("**/storefront/orders/DH000001", route => route.fulfill({ json: pending }));
  await page.goto("/orders/DH000001");
  await expect(page.getByRole("heading", { name: "Địa chỉ nhận hàng" })).toBeVisible();
  await expect(page.getByText(reason)).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Lý do hủy đơn hàng" })).toHaveCount(0);
});

test("order detail and guest lookup display only the public cancellation reason",async({page})=>{
  await mockApi(page);
  const reason="Sách bị hỏng khi đóng gói. Nhà sách xin lỗi bạn.";
  const item={...order,status:"DA_HUY",payment_method:"VNPAY",payment_status:"CHO_HOAN_TIEN",cancellation_reason:reason,
    tracking:{...order.tracking,carrier:"GHN",status:"DA_HOAN_VE",ghn_status:"cancel",history:[
      {status:"DA_HOAN_VE",description:"GHN xác nhận hủy",location:null,created_at:"2026-12-14T17:00:00Z"},
    ]}};
  await page.route("**/storefront/orders/DH000001",route=>route.fulfill({json:item}));
  await page.route("**/storefront/orders/lookup",route=>route.fulfill({json:{item}}));
  await page.goto("/orders/DH000001");
  await expect(page.getByText(reason,{exact:true})).toBeVisible();
  await expect(page.getByText("Nhà sách đang xử lý hoàn tiền cho bạn.")).toBeVisible();
  await expect(page.locator(".delivery-timeline")).toContainText("Đã hủy vận đơn");
  await expect(page.getByText("Đã hoàn về",{exact:true})).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Hủy đơn hàng"})).toHaveCount(0);
  await page.goto("/orders/lookup");
  await page.getByLabel("Mã đơn hàng").fill(order.order_code);
  await page.getByLabel("Số điện thoại nhận hàng").fill(order.receiver.phone);
  await page.getByRole("button",{name:"Tra cứu đơn hàng"}).click();
  await expect(page.getByRole("heading",{name:"Lý do hủy đơn hàng"})).toBeVisible();
  await expect(page.getByText(reason,{exact:true})).toBeVisible();
});

test("guest sees no fabricated carrier when an order has no shipment",async({page})=>{
  await mockApi(page,{withoutTracking:true});
  await page.goto("/orders/lookup");
  await page.getByLabel("Mã đơn hàng").fill("DH000001");
  await page.getByLabel("Số điện thoại nhận hàng").fill("0912345678");
  await page.getByRole("button",{name:"Tra cứu đơn hàng"}).click();

  const panel=page.locator(".order-delivery-panel");
  await expect(panel.locator(".delivery-carrier-details")).toHaveText("Chưa có vận đơn");
  await expect(panel.getByText("Đội giao hàng Lạc Việt")).toHaveCount(0);
  await expect(panel.getByText(/Mã vận đơn/)).toHaveCount(0);
  await expect(panel.locator(".delivery-timeline-event")).toHaveCount(1);
  await expect(panel.locator(".delivery-timeline-event").first()).toContainText("Chờ xác nhận");
});

test("customer can refresh shipment tracking without reloading the order page",async({page})=>{
  const apiState=await mockApi(page);
  await page.goto("/orders/DH000001");
  await expect(page.getByRole("heading",{name:"Đơn hàng DH000001"})).toBeVisible();

  const shipmentPanel=page.locator(".order-delivery-panel");
  await expect(shipmentPanel.locator(".delivery-timeline")).toContainText("Đang vận chuyển");
  await expect(shipmentPanel.getByText("Đơn hàng đang trên đường giao")).toBeVisible();

  apiState.setTrackingState("GIAO_THANH_CONG","Đơn hàng đã được giao cho người nhận.");
  await shipmentPanel.getByRole("button",{name:"Làm mới hành trình"}).click();

  await expect(shipmentPanel.locator(".delivery-timeline")).toContainText("Đã giao");
  await expect(shipmentPanel.getByText("Đơn hàng đã được giao cho người nhận.")).toBeVisible();
  await expect(shipmentPanel.getByRole("button",{name:"Làm mới hành trình"})).toBeEnabled();
});

test("customer can complete an order after the internal delivery is confirmed",async({page})=>{
  const apiState=await mockApi(page);
  apiState.setOrderState("DA_GIAO","THANH_CONG");
  apiState.setTrackingState("GIAO_THANH_CONG","Đơn hàng đã giao cho người nhận.");
  page.on("dialog",dialog=>dialog.accept());

  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page.getByText("Giỏ hàng của tài khoản đã được tải.")).toBeVisible();

  await page.goto("/orders/DH000001");
  await expect(page.getByRole("heading",{name:"Đơn hàng DH000001"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Hoàn tất đơn"})).toBeVisible();
  await expect(page.getByText(/tự động hoàn tất sau 24 giờ/)).toBeVisible();

  await page.getByRole("button",{name:"Hoàn tất đơn"}).click();

  await expect(page.locator(".order-detail-heading .status-pill")).toHaveText("Hoàn tất");
  await expect(page.getByText(/Đơn hàng đã được hoàn tất/)).toBeVisible();
  await expect(page.getByRole("button",{name:"Hoàn tất đơn"})).toHaveCount(0);
  expect(apiState.getCompletionCalls()).toBe(1);
});

test("customer order history shows carrier, tracking code and shipment status on desktop and mobile",async({page})=>{
  const apiState=await mockApi(page);
  apiState.setOrderList([{
    order_code:"DH000001",created_at:"2026-12-14T15:00:00Z",
    status:"DANG_GIAO",payment_status:"COD_CHO_THU",total:180000,
    line_count:1,payment_method:"COD",
    carrier:"Đội giao hàng Lạc Việt",tracking_code:"LV-000001",
    tracking_url:null,shipment_status:"DANG_GIAO",items:order.items,
  }]);

  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page.getByText("Giỏ hàng của tài khoản đã được tải.")).toBeVisible();

  await page.locator(".account-shortcuts a").nth(1).click();
  await expect(page).toHaveURL(/orders$/);
  const card=page.locator(".purchase-card").filter({hasText:"DH000001"});
  await expect(card).toBeVisible();
  await expect(card).toContainText("Đội giao hàng Lạc Việt");
  await expect(card).toContainText("LV-000001");
  await expect(card).toContainText("Đang giao");
  await expect(card.getByRole("button",{name:"Mua lại"})).toHaveCount(0);

  await page.setViewportSize({width:390,height:844});
  await expect(card).toBeVisible();
  await expect(card).toContainText("Đội giao hàng Lạc Việt");
  await expect(card).toContainText("LV-000001");
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);

  await card.getByRole("link",{name:"Xem chi tiết"}).click();
  await expect(page.getByRole("heading",{name:"Đơn hàng DH000001"})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Địa chỉ nhận hàng"})).toBeVisible();
  await expect(page.getByText("Đơn vị vận chuyển đã lấy hàng")).toBeVisible();
  await expect(page.getByText("Đơn hàng đang trên đường giao")).toBeVisible();
});

test("completed orders show product lines, chat and a stock-checked repeat purchase",async({page})=>{
  const state=await mockApi(page);
  const book={...order.items[0],image_url:"/assets/products/SP001.webp",publisher:"NXB Trẻ",publication_year:2026};
  const pens={product_code:otherProduct.product_code,name:otherProduct.name,quantity:2,line_total:30000,brand:"Lạc Việt"};
  const completed={...order,status:"DA_HOAN_TAT",payment_status:"COD_DA_THU",carrier:"GHN",
    tracking_code:"GHN-123",tracking_url:"https://donhang.ghn.vn/",shipment_status:"GIAO_THANH_CONG",
    line_count:2,items:[book,pens],total:201800};
  state.setOrderList([completed,{...completed,order_code:"DH000002",items:[book],line_count:1,total:171800}]);
  await page.route("**/storefront/auth/me",route=>route.fulfill({json:{authenticated:true,
    customer:{customer_code:"KH000001",full_name:"An"}}}));
  await page.route("**/storefront/chat/messages*",route=>route.fulfill({json:{customer_code:"KH000001",items:[],more:false}}));
  let attempts=0;
  await page.route("**/storefront/orders/DH000001/reorder",route=>{
    expect(route.request().method()).toBe("POST");
    expect(route.request().headers()["x-csrf-token"]).toBe("e2e-csrf");
    attempts++;
    if(attempts===1)return route.fulfill({status:409,json:{detail:"Không đủ hàng."}});
    return route.fulfill({json:fullCart()});
  });
  await page.goto("/orders");
  const card=page.getByRole("article",{name:"Đơn hàng DH000001"});
  await expect(page.locator(".purchase-card")).toHaveCount(2);
  await expect(card.locator(".purchase-line b")).toHaveText([product.name,otherProduct.name]);
  await expect(card.locator(".purchase-line img").first()).toHaveAttribute("src",book.image_url);
  await expect(card.locator(".purchase-line").last()).toContainText("×2");
  await expect(card.locator(".purchase-line").last()).toContainText("30.000");
  await expect(card.locator(".purchase-total")).toContainText("201.800");
  await expect(card.locator(".purchase-state")).toContainText("Hoàn tất");
  await expect(card.getByRole("link",{name:"Tra cứu vận đơn"})).toHaveAttribute("href",completed.tracking_url);
  await card.getByRole("button",{name:"Liên hệ nhà sách"}).click();
  await expect(page.getByRole("dialog",{name:"Liên hệ nhân viên"})).toBeVisible();
  await page.getByRole("button",{name:"Thu gọn trò chuyện"}).click();
  await page.setViewportSize({width:360,height:800});
  await expect(card.getByRole("link",{name:"Xem chi tiết"})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await card.getByRole("button",{name:"Mua lại"}).click();
  await expect(card.getByRole("alert")).toHaveText("Không đủ hàng.");
  await card.getByRole("button",{name:"Mua lại"}).click();
  await expect(page).toHaveURL(/\/cart$/);
  expect(attempts).toBe(2);
});

test("history distinguishes receipts from online orders with the same code",async({page})=>{
  const state=await mockApi(page);
  await page.route("**/storefront/auth/me",route=>route.fulfill({json:{authenticated:true,
    customer:{customer_code:"KH000001",full_name:"An"}}}));
  const pos={channel:"pos",order_code:order.order_code,created_at:"2026-12-14T15:00:00Z",
    status:"HOAN_MOT_PHAN",payment_method:"TIEN_MAT",payment_status:"HOAN_MOT_PHAN",
    line_count:2,subtotal:180000,discount:18000,total:162000,refund:27000,
    items:[order.items[0],{product_code:otherProduct.product_code,name:otherProduct.name,
      unit_price:15000,quantity:2,line_total:30000,brand:"Lạc Việt"}]};
  state.setOrderList([pos,{...order,channel:"online",status:"DA_GIAO",line_count:1,carrier:"GHN",tracking_code:"GHN01"}]);
  await page.goto("/orders");
  const tabs=page.getByRole("group",{name:"Lọc theo kênh mua"});
  const filter=page.getByLabel("Lọc trạng thái đơn hàng");
  const receipt=page.getByRole("article",{name:"Hóa đơn tại quầy DH000001"});
  const online=page.getByRole("article",{name:"Đơn hàng DH000001"});
  await expect(online.locator(".purchase-channel")).toHaveText("Online");
  await expect(online.getByRole("link",{name:"Xem chi tiết"})).toHaveAttribute("href","/orders/DH000001");
  await expect(receipt.locator(".purchase-channel")).toHaveText("Tại quầy");
  await expect(receipt.locator(".purchase-state")).toContainText("Đã hoàn một phần");
  await expect(receipt).toContainText("Tiền mặt");
  await expect(receipt.locator("a[href^='/orders/'],.purchase-shipping")).toHaveCount(0);
  await expect(receipt.getByRole("button",{name:"Mua lại"})).toHaveCount(0);
  await receipt.getByRole("button",{name:"Xem hóa đơn"}).click();
  const details=receipt.getByRole("region",{name:"Chi tiết hóa đơn DH000001"});
  await expect(details).toContainText("135.000");
  await expect(details).toContainText("18.000");
  await expect(details).toContainText("27.000");
  await page.setViewportSize({width:360,height:800});
  await expect(details).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await tabs.getByRole("button",{name:"Tại quầy"}).click();
  await expect(online).toHaveCount(0);
  await expect(receipt).toBeVisible();
  await expect(filter.locator('option[value="DANG_GIAO"]')).toHaveCount(0);
  await filter.selectOption("HOAN_MOT_PHAN");
  await expect(receipt).toBeVisible();
  await tabs.getByRole("button",{name:"Online"}).click();
  await expect(filter).toHaveValue("");
  await expect(online).toBeVisible();
  await expect(receipt).toHaveCount(0);
  await tabs.getByRole("button",{name:"Tất cả"}).click();
  await expect(page.locator(".purchase-card")).toHaveCount(2);
});

test("customer order history filters by status and order code and paginates",async({page})=>{
  const apiState=await mockApi(page);
  apiState.setOrderList(Array.from({length:22},(_,index)=>({
    order_code:"DH"+String(index+1).padStart(6,"0"),
    created_at:"2026-12-14T15:00:00Z",
    status:index%2===0?"DANG_GIAO":"DA_GIAO",
    payment_status:"COD_CHO_THU",
    total:180000,
    line_count:1,
    payment_method:"COD",
    carrier:index===0?"Đội giao hàng Lạc Việt":null,
    tracking_code:index===0?"LV-000001":null,
    tracking_url:null,
    shipment_status:index===0?"DANG_GIAO":null,
  })));

  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await page.locator(".account-shortcuts a").nth(1).click();
  await expect(page).toHaveURL(/orders$/);

  await expect(page.locator(".purchase-card")).toHaveCount(20);
  await expect(page.locator(".orders-pagination")).toContainText("Trang 1 / 2");
  await expect(page.locator(".orders-pagination")).toContainText("22 đơn hàng");
  await page.locator(".orders-pagination").getByRole("button",{name:"Tiếp"}).click();
  await expect(page.locator(".purchase-card")).toHaveCount(2);
  await expect(page.locator(".orders-pagination")).toContainText("Trang 2 / 2");
  await page.locator(".orders-pagination").getByRole("button",{name:"Trước"}).click();
  await expect(page.locator(".purchase-card")).toHaveCount(20);

  await page.getByLabel("Lọc trạng thái đơn hàng").selectOption("DANG_GIAO");
  await expect(page.locator(".purchase-card")).toHaveCount(11);
  await expect(page.locator(".purchase-card").first()).toContainText("Đang giao");
  await expect(page.locator(".orders-pagination")).toContainText("Trang 1 / 1");

  await page.getByLabel("Tìm mã đơn hàng").fill("DH000001");
  await expect(page.locator(".purchase-card")).toHaveCount(1);
  await expect(page.locator(".purchase-card").first()).toContainText("DH000001");
  await expect(page.locator(".orders-pagination")).toContainText("1 đơn hàng");

  await page.getByLabel("Tìm mã đơn hàng").fill("DH-NOT-FOUND");
  await expect(page.getByText("Không tìm thấy đơn hàng phù hợp")).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(1280);
});

test("order history goes back to the last page if a status change empties the next one",async({page})=>{
  const state=await mockApi(page);
  const items=Array.from({length:21},(_,i)=>({
    order_code:"DH"+String(i+1).padStart(6,"0"),created_at:"2026-12-14T15:00:00Z",status:"DANG_GIAO",
    payment_status:"COD_CHO_THU",total:180000,line_count:1,payment_method:"COD",channel:"online",
  }));
  state.setOrderList(items);
  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await page.locator(".account-shortcuts a").nth(1).click();
  const status=page.getByLabel("Lọc trạng thái đơn hàng");
  const pager=page.locator(".orders-pagination");
  const first=page.waitForResponse(res=>res.url().includes("status=DANG_GIAO"));
  await status.selectOption("DANG_GIAO");
  await first;
  await expect(pager).toContainText("21 đơn hàng");
  state.setOrderList([...items.slice(0,20),{...items[20],status:"DA_GIAO"}]);
  await pager.getByRole("button",{name:"Tiếp"}).click();
  await expect(pager).toContainText("Trang 1 / 1");
  await expect(pager).toContainText("20 đơn hàng");
  await expect(status).toHaveValue("DANG_GIAO");
  await expect(page.locator(".purchase-card")).toHaveCount(20);
  await expect(pager.getByRole("button",{name:"Tiếp"})).toBeDisabled();
});

test("customer can cancel their own unprepared COD order",async({page})=>{
  const apiState=await mockApi(page);
  apiState.setOrderList([{
    order_code:"DH000001",created_at:"2026-12-14T15:00:00Z",
    status:"CHO_XAC_NHAN",payment_status:"COD_CHO_THU",total:180000,
    line_count:1,payment_method:"COD",carrier:null,tracking_code:null,
    tracking_url:null,shipment_status:null,
  }]);

  page.on("dialog",dialog=>dialog.accept());
  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await page.locator(".account-shortcuts a").nth(1).click();
  await expect(page).toHaveURL(/orders$/);
  const row=page.locator(".purchase-card").filter({hasText:"DH000001"});
  await expect(row).toBeVisible();
  await row.getByRole("link",{name:"Xem chi tiết"}).click();

  await expect(page.getByRole("heading",{name:"Đơn hàng DH000001"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Hủy đơn hàng"})).toBeVisible();
  await page.getByRole("button",{name:"Hủy đơn hàng"}).click();

  await expect(page.getByRole("status")).toContainText("Đã hủy đơn hàng DH000001");
  await expect(page.locator(".order-detail-heading .status-pill")).toHaveText("Đã hủy");
  await expect(page.getByRole("button",{name:"Hủy đơn hàng"})).toHaveCount(0);
  await expect(page.getByText("Không thu COD",{exact:true})).toBeVisible();
  expect(apiState.getCancellationCalls()).toBe(1);
});

test("customer cannot cancel a paid VNPay order",async({page})=>{
  const apiState=await mockApi(page);
  apiState.setOrderState("CHO_XAC_NHAN","THANH_CONG");
  apiState.setOrderList([{
    order_code:"DH000001",created_at:"2026-12-14T15:00:00Z",
    status:"CHO_XAC_NHAN",payment_status:"THANH_CONG",total:180000,
    line_count:1,payment_method:"VNPAY",carrier:null,tracking_code:null,
    tracking_url:null,shipment_status:null,
  }]);

  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await page.locator(".account-shortcuts a").nth(1).click();
  const row=page.locator(".purchase-card").filter({hasText:"DH000001"});
  await row.getByRole("link",{name:"Xem chi tiết"}).click();

  await expect(page.getByRole("heading",{name:"Đơn hàng DH000001"})).toBeVisible();
  await expect(page.getByRole("button",{name:"Hủy đơn hàng"})).toHaveCount(0);
  await expect(page.getByText(/Đơn thanh toán trực tuyến cần được kiểm tra hoàn tiền/)).toBeVisible();
  expect(apiState.getCancellationCalls()).toBe(0);
});

test("VNPay return waits for IPN confirmation before showing paid",async({page})=>{
  const apiState=await mockApi(page);
  await page.goto("/payment-result?payment=success&transaction=123");
  await expect(page.getByText("VNPay đã báo thành công – đang đối chiếu")).toBeVisible();
  await expect(page.getByText(/đang đối chiếu IPN/)).toBeVisible();
  await expect(page.getByText("Thanh toán thành công")).toBeVisible({timeout:10000});
  await expect(page.getByText(/VNPay đã được máy chủ xác nhận/)).toBeVisible();
  await expect(page.getByRole("link",{name:"Xem chi tiết đơn hàng"})).toHaveAttribute("href","/orders/DH000001");
  expect(apiState.getPaymentChecks()).toBeGreaterThanOrEqual(2);
});


test("customer registration requires email verification before sign in",async({page})=>{
  const apiState=await mockApi(page);await page.goto("/account");
  await page.getByRole("button",{name:"Tạo tài khoản"}).click();
  await page.getByLabel("Họ và tên").fill("Nguyễn An");
  await page.getByLabel("Số điện thoại").fill("0912345678");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("Passw0rd");
  await page.getByRole("button",{name:"Tạo tài khoản"}).last().click();
  await expect(page.getByText(/Tài khoản đã được tạo thành công\. Email xác minh đã được gửi đến/)).toBeVisible();
  await expect(page.getByRole("status")).toContainText("an@example.test");
  await expect(page.getByRole("heading",{name:"Đăng nhập Lạc Việt"})).toBeVisible();
  await expect(page.getByLabel("Mật khẩu")).toBeVisible();
  await page.getByRole("button",{name:"Gửi lại email xác minh"}).click();
  await expect(page.getByText(/Yêu cầu gửi lại email xác minh đã được tiếp nhận/)).toBeVisible();
  expect(apiState.getVerificationResends()).toBe(1);
});

test("registration reports when the verification email could not be sent",async({page})=>{
  await mockApi(page,{emailDeliveryFailed:true});
  await page.goto("/account");
  await page.getByRole("button",{name:"Tạo tài khoản"}).click();
  await page.getByLabel("Họ và tên").fill("Nguyễn An");
  await page.getByLabel("Số điện thoại").fill("0912345678");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("Passw0rd");
  await page.getByRole("button",{name:"Tạo tài khoản"}).last().click();
  const feedback=page.getByRole("alert");
  await expect(feedback).toContainText("email xác minh đến an@example.test chưa gửi được");
  await expect(feedback).toContainText("không cần đăng ký lại");
});

test("registration validation errors identify the field and how to fix it",async({page})=>{
  await mockApi(page,{invalidRegistration:true});
  await page.goto("/account");
  await page.getByRole("button",{name:"Tạo tài khoản"}).click();
  await page.getByLabel("Họ và tên").fill("Nguyễn An");
  await page.getByLabel("Số điện thoại").fill("abc");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("Passw0rd");
  await page.getByRole("button",{name:"Tạo tài khoản"}).last().click();
  const feedback=page.getByRole("alert");
  await expect(feedback).toContainText("Số điện thoại");
  await expect(feedback).toContainText("9–15 chữ số");
});

test("re-registering an unverified email gives clear guidance and returns to sign in",async({page})=>{
  await mockApi(page,{existingUnverifiedEmail:true});
  await page.goto("/account");
  await page.getByRole("button",{name:"Tạo tài khoản"}).click();
  await page.getByLabel("Họ và tên").fill("Nguyễn An");
  await page.getByLabel("Số điện thoại").fill("0912345678");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("Passw0rd");
  await page.getByRole("button",{name:"Tạo tài khoản"}).last().click();
  await expect(page.getByText(/Email này đã có tài khoản nhưng chưa được xác minh/)).toBeVisible();
  await expect(page.getByRole("heading",{name:"Đăng nhập Lạc Việt"})).toBeVisible();
  await expect(page.getByLabel("Email")).toHaveValue("an@example.test");
  await expect(page.getByLabel("Mật khẩu")).toBeVisible();
});

test("customer can verify email from the message link",async({page})=>{
  await mockApi(page);
  await page.goto("/account#verify-email=abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG");
  await expect(page.getByRole("heading",{name:"Xác minh email"})).toBeVisible();
  await page.getByRole("button",{name:"Xác minh email"}).click();
  await expect(page.getByText("Email đã được xác minh. Bạn có thể đăng nhập.")).toBeVisible();
  await expect(page.getByLabel("Email")).toBeVisible();
});

test("customer can request and complete a password reset",async({page})=>{
  const apiState=await mockApi(page);await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByRole("button",{name:"Quên mật khẩu?"}).click();
  await expect(page.getByRole("heading",{name:"Khôi phục mật khẩu"})).toBeVisible();
  await page.getByRole("button",{name:"Gửi hướng dẫn đặt lại"}).click();
  await expect(page.getByText(/Yêu cầu đã được tiếp nhận\. Nếu email thuộc tài khoản hợp lệ/)).toBeVisible();
  expect(apiState.getPasswordResetRequests()).toBe(1);

  await page.goto("/account#reset-password=abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG");
  await expect(page.getByRole("heading",{name:"Đặt lại mật khẩu"})).toBeVisible();
  const resetCard=page.locator(".auth-action-card");
  await resetCard.locator('input[type="password"]').nth(0).fill("NewPass8");
  await resetCard.locator('input[type="password"]').nth(1).fill("NewPass8");
  await expect(resetCard.getByRole("button",{name:"Hiện mật khẩu"})).toHaveCount(2);
  await resetCard.getByRole("button",{name:"Đặt lại mật khẩu"}).click();
  await expect(page.getByText(/Đã đặt lại mật khẩu/)).toBeVisible();
  await expect(page.getByLabel("Email")).toBeVisible();
});


test("late VNPay capture shows the pending refund instead of waiting for another IPN",async({page})=>{
  const apiState=await mockApi(page);
  apiState.setOrderState("DA_HUY","CHO_HOAN_TIEN");
  await page.goto("/payment-result?payment=success&transaction=123");
  await expect(page.getByText("Đang chờ hoàn tiền")).toBeVisible();
  await expect(page.getByText(/Bạn không cần thanh toán lại/)).toBeVisible();
  await expect(page.getByText("Thanh toán thành công")).toHaveCount(0);
});

test("GHN requires the current address and payment quote and retries the same purchase",async({page})=>{
  const state=await mockApi(page);
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:{...fullCart(),ghn_available:true}}));
  const payments:string[]=[];
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>{
    const body=route.request().postDataJSON();
    expect(body).toMatchObject({province_id:1000017,ward_id:1000101,cart_revision:"a".repeat(64)});
    expect(body).not.toHaveProperty("receiver_phone");
    payments.push(body.payment_method);
    const fee=body.payment_method==="COD"?21800:19000;
    return route.fulfill({json:{quote:"offer-"+payments.length,weight:450,shipping_fee:fee,total:150000+fee}});
  });
  await page.goto("/checkout");
  await expect(page.locator(".checkout-delivery-panel input[type=radio]")).toHaveCount(0);
  await expect(page.getByRole("button",{name:/Lấy phí GHN|Cập nhật phí GHN/})).toHaveCount(0);
  const submit=page.getByRole("button",{name:"Đặt hàng"});
  const total=page.locator(".checkout-total-final");
  await fillRecipient(page);
  await expect(total).toContainText(/171[.,]800/);
  await expect(page.getByText(/Phí có hiệu lực/)).toHaveCount(0);
  await page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà").fill("10 Nguyễn Văn Linh");
  await expect(submit).toBeDisabled();
  await expect(submit).toBeEnabled();
  await page.getByRole("radio",{name:/qua VNPay/}).check();
  await expect(page.getByRole("button",{name:/Tiếp tục đến VNPay/})).toBeDisabled();
  await expect(total).toContainText(/169[.,]000/);
  await page.getByRole("radio",{name:/khi nhận hàng/}).check();
  await expect(total).toContainText(/171[.,]800/);
  await submit.click();
  await expect(page.locator(".shop-inline-error")).toContainText("Temporary checkout failure");
  await submit.click();
  await expect(page).toHaveURL(/orders\/DH000001$/);
  expect(payments).toEqual(["COD","COD","VNPAY","COD"]);
  expect(state.getCheckout()).toMatchObject({shipping_method:"GHN",ghn_quote:"offer-4",expected_total:171800});
  expect(state.getCheckoutIdempotencyKeys()[0]).toBe(state.getCheckoutIdempotencyKeys()[1]);
});

test("missing GHN configuration or a failed rate never falls back to cart shipping",async({page})=>{
  const state=await mockApi(page);
  let available=false;
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:{
    ...fullCart(),ghn_available:available,shipping_fee:30000,total:180000,
  }}));
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>
    route.fulfill({status:502,json:{detail:"GHN chưa phản hồi."}}));
  await page.goto("/checkout");
  await fillRecipient(page);
  const submit=page.getByRole("button",{name:"Đặt hàng"});
  await expect(submit).toBeDisabled();
  await expect(page.getByText(/GHN tạm thời chưa sẵn sàng/)).toBeVisible();
  available=true;
  await page.getByRole("button",{name:"Kiểm tra lại GHN"}).click();
  await expect(page.locator(".shop-inline-error")).toContainText("GHN chưa phản hồi.");
  await expect(page.locator(".checkout-total-final")).toContainText("—");
  await expect(submit).toBeDisabled();
  expect(state.getCheckoutIdempotencyKeys()).toHaveLength(0);
});

test("Huế uses GHN ward IDs even when only one destination gets a fee",async({page})=>{
  await mockApi(page);
  const oldRequests:string[]=[];
  page.on("request",req=>{if(req.url().includes("/address-catalog"))oldRequests.push(req.url());});
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart()}));
  const ids:number[]=[];
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>{
    const body=route.request().postDataJSON();
    ids.push(body.ward_id);
    expect(body.province_id).toBe(1000034);
    expect(body).not.toHaveProperty("province_code");
    expect(body).not.toHaveProperty("commune_code");
    expect(body).not.toHaveProperty("ghn_area");
    if(body.ward_id===1000321)
      return route.fulfill({status:422,json:{detail:"GHN chưa xác định được phường/xã trên tuyến này."}});
    return route.fulfill({json:{quote:"offer",weight:450,shipping_fee:26000,total:176000}});
  });
  await page.goto("/checkout");
  await fillRecipient(page,false);
  const province=page.getByLabel("Tỉnh / Thành phố"),ward=page.getByLabel("Phường / Xã / Đặc khu");
  await province.selectOption({label:"Huế"});
  const submit=page.getByRole("button",{name:"Đặt hàng"});
  await expect(submit).toBeDisabled();
  await ward.selectOption({label:"Phường Thuận Hóa"});
  await expect(ward.locator("option",{hasText:"Hải Châu"})).toHaveCount(0);
  await page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà").fill("16 Lê Lợi");
  await expect(page.locator(".shop-inline-error")).toContainText("GHN chưa xác định");
  await expect(submit).toBeDisabled();
  await expect(page.getByRole("combobox")).toHaveCount(2);
  await ward.selectOption({label:"Xã Quảng Điền"});
  await expect(page.locator(".checkout-total-final")).toContainText(/176[.,]000/);
  await expect(submit).toBeEnabled();
  await ward.selectOption({label:"Phường Thuận Hóa"});
  await expect(submit).toBeDisabled();
  await expect.poll(()=>ids).toEqual([1000321,1000322,1000321]);
  expect(oldRequests).toEqual([]);
});

test("a failed GHN ward list can be reloaded without losing the province",async({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart()}));
  await page.route("**/shipping/ghn/wards?province_id=1000034",route=>
    route.fulfill({status:502,json:{detail:"GHN chưa phản hồi."}}),{times:1});
  await page.goto("/checkout");
  await page.getByLabel("Tỉnh / Thành phố").selectOption({label:"Huế"});
  const ward=page.getByLabel("Phường / Xã / Đặc khu");
  await expect(ward).toBeDisabled();
  await page.getByRole("button",{name:"Tải lại địa chỉ GHN"}).click();
  await ward.selectOption({label:"Phường Thuận Hóa"});
  await expect(ward).toHaveValue("1000321");
});

test("checkout uses saved GHN IDs even with duplicate names and blocks obsolete IDs",async({page})=>{
  await mockApi(page);
  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page.getByText("Giỏ hàng của tài khoản đã được tải.")).toBeVisible();
  await page.goto("/checkout");
  const ward=page.getByLabel("Phường / Xã / Đặc khu");
  await expect(page.locator(".checkout-address.selected")).toContainText(address.address_detail);
  await expect(ward).toHaveCount(0);
  const fee=page.locator(".checkout-delivery-title.quoted");
  await expect(fee).toBeVisible();
  await page.route("**/shipping/ghn/wards?province_id=1000017",route=>
    route.fulfill({json:{province_id:1000017,wards:[
      {_id:1000101,name:"Phường Hải Châu"},{_id:1000102,name:"Phường Hải Châu"},
    ]}}));
  await page.reload();
  await expect(fee).toBeVisible();
  await page.getByRole("button",{name:"Chỉnh sửa",exact:true}).click();
  await expect(page.getByLabel("Tỉnh / Thành phố")).toHaveValue("1000017");
  await expect(ward).toHaveValue("1000101");
  await page.route("**/shipping/ghn/wards?province_id=1000017",route=>
    route.fulfill({json:{province_id:1000017,wards:[{_id:1000102,name:"Phường Hải Châu"}]}}));
  await page.reload();
  await expect(page.getByText(/Địa chỉ đã lưu chưa khớp danh mục GHN/)).toBeVisible();
  await expect(ward).toHaveCount(0);
  await page.getByRole("button",{name:"Chỉnh sửa",exact:true}).click();
  await expect(ward).toHaveValue("");
  await expect(fee).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Đặt hàng"})).toBeDisabled();
});

test("Vỹ Dạ preview requires a click and stays bound to the receiver and address",async({page})=>{
  const state=await mockApi(page);
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart()}));
  let previews=0;
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>{
    const body=route.request().postDataJSON();
    expect(body).toMatchObject({province_id:1000034,ward_id:1000326});
    expect(body).not.toHaveProperty("receiver_phone");
    expect(body).not.toHaveProperty("receiver_name");
    if(!body.preview)return route.fulfill({status:422,json:{detail:{
      message:"GHN chưa xác định được tuyến.",preview_ticket:"only-this-request",
    }}});
    expect(body.preview).toEqual({ticket:"only-this-request",receiver_name:"Nguyễn An",receiver_phone:"0912345678"});
    previews++;
    return route.fulfill({json:{quote:"preview-hue",weight:450,shipping_fee:26000,total:176000}});
  });
  await page.goto("/checkout");
  await fillRecipient(page,false);
  await page.getByLabel("Tỉnh / Thành phố").selectOption({label:"Huế"});
  await page.getByLabel("Phường / Xã / Đặc khu").selectOption({label:"Phường Vỹ Dạ"});
  const street=page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà");
  const submit=page.getByRole("button",{name:"Đặt hàng"});
  const preview=page.getByRole("button",{name:"Cho phép xem trước với GHN"});
  await street.fill("20 Lâm Hoằng");
  await expect(preview).toBeVisible();
  await expect(page.locator(".ghn-preview-offer")).toContainText("tên, số điện thoại và địa chỉ");
  await expect(submit).toBeDisabled();
  expect(previews).toBe(0);
  await street.fill("20 đường Lâm Hoằng");
  await expect(preview).toHaveCount(0);
  await preview.click();
  await expect(page.locator(".checkout-total-final")).toContainText(/176[.,]000/);
  await expect(submit).toBeEnabled();
  const phone=page.getByLabel("Số điện thoại");
  await phone.fill("0912345679");
  await expect(submit).toBeDisabled();
  await phone.fill("0912345678");
  await preview.click();
  await submit.click();
  await expect.poll(()=>state.getCheckout()).toMatchObject({ward_id:1000326,ghn_quote:"preview-hue",expected_total:176000});
  expect(state.getCheckout()).not.toHaveProperty("preview");
  expect(previews).toBe(2);
});

test("address changes debounce, discard late rates and never expire a matching fee",async({page})=>{
  await mockApi(page);
  await page.clock.install();
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart()}));
  const seen:string[]=[];
  let release!:()=>void;
  const hold=new Promise<void>(resolve=>{release=resolve;});
  await page.route("**/api/v1/storefront/shipping/ghn/quote",async route=>{
    const street=route.request().postDataJSON().address_detail;
    seen.push(street);
    if(street==="12 Nguyễn Văn Linh")await hold;
    const fee=street==="12 Nguyễn Văn Linh"?41000:22300;
    await route.fulfill({json:{shipping_fee:fee,total:150000+fee,weight:450,quote:"q-"+fee}}).catch(()=>{});
  });
  await page.goto("/checkout");
  await fillRecipient(page);
  await expect.poll(()=>seen.length).toBe(1);
  const street=page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà");
  await street.fill("13");
  await street.fill("13 Nguyễn");
  await street.fill("13 Nguyễn Văn Linh");
  const total=page.locator(".checkout-total-final");
  await expect(total).toContainText(/172[.,]300/);
  release();
  await page.clock.fastForward(660000);
  await expect(total).toContainText(/172[.,]300/);
  expect(seen).toEqual(["12 Nguyễn Văn Linh","13 Nguyễn Văn Linh"]);
  await street.fill("");
  await expect(total).toContainText("—");
  await expect(page.getByRole("button",{name:"Đặt hàng"})).toBeDisabled();
});

test("a mismatched quote cannot enable checkout, retry recovers without changing the address",async({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart()}));
  let attempts=0;
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>
    route.fulfill({json:{quote:"q",shipping_fee:21000,total:++attempts===1?171800:171000,weight:450}}));
  await page.goto("/checkout");
  await fillRecipient(page);
  await expect(page.locator(".ghn-quote")).toContainText("chưa khớp");
  const submit=page.getByRole("button",{name:"Đặt hàng"});
  await expect(submit).toBeDisabled();
  await page.getByRole("button",{name:"Thử lại",exact:true}).click();
  await expect(submit).toBeEnabled();
  await expect(page.locator(".checkout-total-final")).toContainText(/171[.,]000/);
  expect(attempts).toBe(2);
});

test("checkout reloads a changed cart from another tab and only reprices a new revision",async({page})=>{
  await mockApi(page);
  let cart=fullCart();
  const revisions:string[]=[];
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:cart}));
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>{
    const key=route.request().postDataJSON().cart_revision;
    revisions.push(key);
    const fee=cart.item_count===1?21000:28000;
    return route.fulfill({json:{quote:key,shipping_fee:fee,total:cart.subtotal+fee,weight:450}});
  });
  await page.goto("/checkout");
  await fillRecipient(page);
  const total=page.locator(".checkout-total-final");
  await expect(total).toContainText(/171[.,]000/);
  cart={...fullCart(2),revision:"b".repeat(64)};
  await page.evaluate(()=>{
    const otherTab=new BroadcastChannel("bookhub.cart");
    otherTab.postMessage("changed");
    otherTab.close();
  });
  await expect(total).toContainText(/328[.,]000/);
  await expect(page.getByLabel("Họ và tên người nhận")).toHaveValue("Nguyễn An");
  const checked=page.waitForResponse("**/api/v1/storefront/cart");
  await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent("pageshow",{persisted:true})));
  await checked;
  await expect(page.getByRole("button",{name:"Đặt hàng"})).toBeEnabled();
  await expect(total).toContainText(/328[.,]000/);
  expect(revisions).toEqual(["a".repeat(64),"b".repeat(64)]);
});

test("chat stays in the bottom right while scrolling on desktop and mobile", async ({ page }) => {
  await mockApi(page);
  const launch = page.getByRole("button", { name: "Liên hệ nhân viên" });
  for (const viewport of [{ width: 1280, height: 720 }, { width: 360, height: 740 }]) {
    await page.setViewportSize(viewport);
    await page.goto("/");
    await expect(launch).toBeInViewport({ ratio: 1 });
    const box = (await launch.boundingBox())!;
    expect(viewport.width - box.x - box.width).toBeLessThanOrEqual(32);
    expect(viewport.height - box.y - box.height).toBeLessThanOrEqual(32);
    await page.evaluate(() => window.scrollTo({ top: document.body.scrollHeight, behavior: "instant" }));
    expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
    expect(await launch.boundingBox()).toEqual(box);
    await launch.click();
    await expect(page.getByRole("dialog", { name: "Liên hệ nhân viên" })).toBeInViewport({ ratio: 1 });
    await page.getByRole("button", { name: "Thu gọn trò chuyện" }).click();
    await expect(launch).toBeFocused();
  }
});

test("global chat works before purchase, with order decisions kept separate", async ({ page }) => {
  await mockApi(page);
  await page.setViewportSize({ width: 390, height: 844 });
  const delivered = { ...order, status: "DA_HOAN_TAT",
    tracking: { ...order.tracking, status: "GIAO_THANH_CONG", delivered_at: "2026-12-14T10:00:00Z" },
    returns: { window_days: 7, deadline: "2026-12-21T10:00:00Z", blocked: null, remaining: { SP000001: 1 },
      requests: [{ id: 41, reason: "Sách bị rách bìa", status: "TU_CHOI", response: "Cần kiểm tra lại mã sản phẩm.",
        created_at: "2026-12-15T10:00:00Z", reviewed_at: "2026-12-15T11:00:00Z", items: order.items }] } };
  let sent = "";
  let answer = false;
  // Deliver a server event independently of the POST response.
  await page.addInitScript(() => {
    class Events {
      onmessage?: () => void;
      signal = () => this.onmessage?.();
      constructor(public url: string) { window.addEventListener(url, this.signal); }
      close() { window.removeEventListener(this.url, this.signal); }
    }
    Object.defineProperty(window, "EventSource", { value: Events });
  });
  await page.route("**/storefront/orders/DH000001", r => r.fulfill({ json: delivered }));
  await page.route(url => url.pathname.endsWith("/storefront/chat/messages"), route => {
    if (route.request().method() === "POST") {
      const post = route.request().postDataJSON();
      expect(post.client_id).toMatch(/^[a-f0-9]{32}$/);
      expect(post).not.toHaveProperty("order_code");
      sent = post.text;
      return route.fulfill({ json: { id: 1 } });
    }
    const after = Number(new URL(route.request().url()).searchParams.get("after"));
    const items = sent ? [{ id: 1, sender: "customer", text: sent }] : [];
    if (answer) items.push({ id: 2, sender: "staff", text: "Mình sẽ kiểm tra giúp bạn." });
    return route.fulfill({ json: { customer_code: "KH000001",
      items: items.filter(m => m.id > after).map(m => ({ ...m, sent_at: "2026-12-15T11:05:00Z" })), more: false } });
  });
  await page.goto("/");
  const launch = page.getByRole("button", { name: "Liên hệ nhân viên" });
  await launch.click();
  await page.getByRole("link", { name: "Đăng nhập để trò chuyện" }).click();
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page.getByText("Giỏ hàng của tài khoản đã được tải.")).toBeVisible();
  await page.goto("/");
  await launch.click();
  const chat = page.getByRole("dialog", { name: "Liên hệ nhân viên" });
  await chat.getByRole("textbox", { name: "Tin nhắn" }).fill("Nhà sách có sách thiếu nhi không?");
  await chat.getByRole("button", { name: "Gửi" }).click();
  await expect(chat.getByRole("log")).toContainText("sách thiếu nhi");
  await chat.getByLabel("Thu gọn trò chuyện").click();
  answer = true;
  await page.evaluate(() => window.dispatchEvent(new Event("/api/v1/storefront/chat/events")));
  await expect(launch.getByLabel("Có tin nhắn mới")).toBeVisible({ timeout: 2000 });
  await launch.click();
  await expect(chat.getByRole("log")).toContainText("Mình sẽ kiểm tra giúp bạn.");
  await page.goto("/cart");
  await launch.click();
  await expect(chat.getByRole("log")).toContainText(sent);
  await expect(chat.getByRole("log")).toContainText("Mình sẽ kiểm tra giúp bạn.");
  expect(await chat.evaluate(el => el.clientWidth >= el.scrollWidth && el.getBoundingClientRect().right <= window.innerWidth)).toBe(true);
  await page.goto("/orders/DH000001");
  const panel = page.locator(".order-support");
  await expect(panel).toContainText("7 ngày");
  await expect(panel).toContainText("Đã từ chối");
  await expect(panel).toContainText("Cần kiểm tra lại mã sản phẩm.");
  await expect(panel.getByRole("log")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /trả hàng|gửi duyệt/i })).toHaveCount(0);
  await expect(launch).toBeVisible();
});

test("typing in the sticky search bar keeps the current scroll position",async({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/products?*",route=>route.fulfill({
    json:{items:Array.from({length:24},(_,i)=>({...product,product_code:"SP"+i}))},
  }));
  for(const width of [1366,390]){
    await page.setViewportSize({width,height:790});
    await page.goto("/");
    await expect(page.locator(".book-card")).toHaveCount(24);
    await expect(page.getByRole("button",{name:"Xem thêm sản phẩm"})).toHaveCount(0);
    await page.getByRole("link",{name:"Khám phá sản phẩm"}).click();
    await expect.poll(()=>page.evaluate(()=>{
      const top=document.querySelector("#store-products")!.getBoundingClientRect().top;
      const header=document.querySelector(".shop-header")!.getBoundingClientRect().bottom;
      return top>=header&&top-header<=25;
    })).toBe(true);
    await page.evaluate(()=>window.scrollTo({top:900,behavior:"instant"}));
    const input=page.getByRole("searchbox",{name:"Tìm kiếm sản phẩm"});
    await input.click();
    for(const key of "sach"){
      await input.pressSequentially(key,{delay:100});
      expect(await page.evaluate(()=>window.scrollY)).toBe(900);
    }
    await input.press("Backspace");
    await expect(input).toHaveValue("sac");
    expect(await page.evaluate(()=>window.scrollY)).toBe(900);
  }
});

test("the shop only searches on submit and uses a separate results page",async({page})=>{
  await mockApi(page);
  const requests:URLSearchParams[]=[];
  await page.route("**/api/v1/storefront/products?*",route=>{
    const params=new URL(route.request().url()).searchParams;
    requests.push(params);
    if(params.get("keyword")==="không tìm thấy")return route.fulfill({json:{items:[]}});
    return route.fallback();
  });
  await page.goto("/");
  await expect(page.locator(".shop-nav a")).toHaveText(["Trang chủ","Sách","Sản phẩm khác","Flash Sale","Bình chọn"]);
  await expect(page.locator(".shop-nav").getByRole("link",{name:"Flash Sale"})).toHaveAttribute("href","/?flash_only=1#store-products");
  await expect(page.locator(".shop-header-actions a")).toHaveCount(3);
  await expect(page.getByRole("link",{name:product.name})).toBeVisible();
  const field=page.getByRole("searchbox",{name:"Tìm kiếm sản phẩm"});
  await field.fill("    ");
  await field.press("Enter");
  await expect(page).toHaveURL(/\/$/);
  const query="Sách & bút + giấy";
  await field.fill("  "+query+"  ");
  await page.waitForTimeout(350); // Longer than the former live-search delay.
  expect(requests.map(p=>p.get("keyword"))).toEqual([""]);
  await expect(page.getByRole("heading",{name:"Sản phẩm nổi bật"})).toBeVisible();
  await field.press("Enter");
  await expect(page).toHaveURL(url=>url.pathname==="/search"&&url.searchParams.get("q")===query);
  await expect(page.locator("h1")).toContainText(query);
  await expect(field).toHaveValue(query);
  await expect(page.locator(".shop-hero, .shop-category-section")).toHaveCount(0);
  await expect(page.getByRole("link",{name:product.name})).toBeVisible();
  await page.setViewportSize({width:360,height:800});
  await field.fill("không tìm thấy");
  await page.getByLabel("Sắp xếp").selectOption("price_asc");
  await expect.poll(()=>requests.at(-1)?.get("sort")).toBe("price_asc");
  expect(requests.at(-1)?.get("keyword")).toBe(query);
  await expect(page.locator("h1")).toContainText(query);
  await expect(page.getByRole("link",{name:product.name})).toBeVisible();
  await page.getByRole("button",{name:"Tìm kiếm",exact:true}).click();
  await expect(page.getByText("Chưa tìm thấy sản phẩm phù hợp")).toBeVisible();
  await expect(page.getByRole("link",{name:"Xem tất cả sản phẩm"})).toHaveAttribute("href","/#store-products");
  await page.goBack();
  await expect(page.locator("h1")).toContainText(query);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.goto("/cart");
  await field.fill("Văn học");
  await field.press("Enter");
  await expect(page).toHaveURL(url=>url.pathname==="/search"&&url.searchParams.get("q")==="Văn học");
  await expect(page.locator("h1")).toContainText("Văn học");
});

test("dragging text out of the catalog filters keeps the pending choice", async ({ page }) => {
  await mockApi(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Bộ lọc" }).click();
  const panel = page.getByRole("form", { name: "Lọc sản phẩm" });
  const choice = panel.getByRole("button", { name: "Công nghệ" });
  await choice.click();
  const label = panel.getByText("Thể loại sách", { exact: true });
  await label.hover({ position: { x: 12, y: 8 } });
  const y = (await label.boundingBox())!.y + 8;
  await page.mouse.down();
  await page.mouse.move(2, y, { steps: 6 });
  await page.mouse.up();
  await expect(choice).toHaveAttribute("aria-pressed", "true");
  await page.mouse.click(2, y);
  await expect(panel).toBeHidden();
});

test("home keeps type and genre in a single menu and only applies confirmed filters",async({page})=>{
  await mockApi(page);
  const queries:URLSearchParams[]=[];
  page.on("request",req=>{
    const url=new URL(req.url());
    if(url.pathname==="/api/v1/storefront/products")queries.push(url.searchParams);
  });
  await page.goto("/");
  await expect(page.getByRole("link",{name:product.name})).toBeVisible();
  await expect(page.locator(".shop-category-section,.shop-type-grid,.shop-genre-list")).toHaveCount(0);
  const toggle=page.getByRole("button",{name:/^Bộ lọc/});
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  const types=panel.getByRole("group",{name:"Loại sản phẩm"});
  const genres=panel.getByRole("group",{name:"Thể loại sách"});
  const books=types.getByRole("button",{name:/^Sách/});
  const technology=genres.getByRole("button",{name:/^Công nghệ/});
  await expect(toggle).toHaveAttribute("aria-expanded","false");
  await expect(panel).toBeHidden();
  await toggle.click();
  await expect(types.getByRole("button")).toHaveCount(3);
  await expect(types.getByRole("button")).toHaveText(["Tất cả sản phẩm","Sách","Sản phẩm khác"]);
  await expect(genres.getByRole("button")).toHaveText(["Tất cả thể loại","Công nghệ"]);
  await expect(panel.locator("select")).toHaveCount(0);
  await expect.poll(async()=>panel.evaluate(el=>{
    const bounds=el.getBoundingClientRect();
    const grid=document.querySelector(".book-grid")!.getBoundingClientRect();
    const toggle=document.querySelector(".catalog-filter-toggle")!.getBoundingClientRect();
    return bounds.top>=toggle.bottom&&bounds.bottom<=grid.top&&Math.abs(bounds.width-grid.width)<1;
  })).toBe(true);
  await books.click();
  await technology.click();
  expect(queries).toHaveLength(1);
  await technology.press("Escape");
  await expect(panel).toBeHidden();
  await expect(toggle).toBeFocused();
  await toggle.press("Enter");
  await expect(types.getByRole("button",{name:/Tất cả sản phẩm/})).toHaveAttribute("aria-pressed","true");
  await expect(genres.getByRole("button",{name:"Tất cả thể loại"})).toHaveAttribute("aria-pressed","true");
  await books.click();
  await technology.click();
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  await expect(panel).toBeHidden();
  await expect(toggle).toHaveText("Bộ lọc");
  await expect(toggle).toHaveClass(/active/);
  await expect(page.getByRole("heading",{name:"Công nghệ"})).toBeVisible();
  await expect.poll(()=>queries.length).toBe(2);
  expect(queries.at(-1)?.get("product_type")).toBe("book");
  expect(queries.at(-1)?.get("genre")).toBe("TL01");
  await toggle.click();
  await expect(technology).toHaveAttribute("aria-pressed","true");
  await types.getByRole("button",{name:/Sản phẩm khác/}).click();
  await expect(genres).toBeHidden();
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  await expect(page.getByRole("link",{name:otherProduct.name})).toBeVisible();
  expect(queries.at(-1)?.has("genre")).toBe(false);
  await toggle.click();
  await panel.getByRole("button",{name:"Xóa bộ lọc"}).click();
  await expect(page.getByRole("link",{name:product.name})).toBeVisible();
  await expect(toggle).toHaveText("Bộ lọc");
  await expect(toggle).not.toHaveClass(/active/);
  expect(queries.at(-1)?.has("product_type")).toBe(false);
});

test("mobile search filters fit in one row with sort and keep the submitted keyword",async({page})=>{
  await mockApi(page);
  await page.setViewportSize({width:320,height:700});
  await page.goto("/search?q=sach&type=book&genre=TL01");
  await expect(page.getByRole("link",{name:product.name})).toBeVisible();
  const toggle=page.getByRole("button",{name:/^Bộ lọc/});
  const sort=page.getByLabel("Sắp xếp");
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  await expect(panel).toBeHidden();
  expect((await toggle.boundingBox())?.y).toBe((await sort.boundingBox())?.y);
  await toggle.click();
  await expect(panel.getByRole("button",{name:/^Sách/})).toHaveAttribute("aria-pressed","true");
  await expect(panel.getByRole("button",{name:/^Công nghệ/})).toHaveAttribute("aria-pressed","true");
  await expect(panel).toBeInViewport({ratio:1});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await panel.getByRole("button",{name:/Sản phẩm khác/}).click();
  await page.getByRole("heading",{name:/Kết quả tìm kiếm/}).click();
  await expect(panel).toBeHidden();
  await page.getByRole("searchbox").fill("chưa gửi");
  await sort.selectOption("price_desc");
  await toggle.click();
  await expect(panel.getByRole("button",{name:/^Công nghệ/})).toHaveAttribute("aria-pressed","true");
  const request=page.waitForRequest(req=>req.url().includes("/products?")&&req.url().includes("product_type=other"));
  await panel.getByRole("button",{name:/Sản phẩm khác/}).click();
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  const params=new URL((await request).url()).searchParams;
  expect(params.get("keyword")).toBe("sach");
  expect(params.get("sort")).toBe("price_desc");
  expect(params.has("genre")).toBe(false);
});

test("a long genre list scrolls on mobile without covering products or blocking product links",async({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/genres",route=>route.fulfill({json:{
    items:Array.from({length:36},(_,i)=>({code:"TL"+i,name:"Thể loại "+i,product_count:i+1})),
    product_types:[{code:"book",name:"Sách",product_count:470},{code:"other",name:"Sản phẩm khác",product_count:30}],
  }}));
  await page.setViewportSize({width:320,height:740});
  await page.goto("/?type=book");
  const toggle=page.getByRole("button",{name:/^Bộ lọc/});
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  await toggle.click();
  const last=panel.getByRole("button",{name:/^Thể loại 35/});
  await expect(last).not.toBeInViewport();
  await last.click();
  await expect(last).toHaveAttribute("aria-pressed","true");
  await expect(panel).toBeInViewport({ratio:1});
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  await expect(page.getByRole("heading",{name:"Thể loại 35"})).toBeVisible();
  await toggle.click();
  await page.getByRole("link",{name:product.name}).click();
  await expect(page).toHaveURL(product.url);
});

test("loading more reconciles a restock across pages and stops on an exact full page", async ({page})=>{
  await mockApi(page);
  const catalog=Array.from({length:48},(_,i)=>({
    ...product,product_code:"BK"+i,name:"Sách "+i,url:"/products/bk"+i,trending:true,
  }));
  await page.route("**/api/v1/storefront/products?*",route=>{
    const params=new URL(route.request().url()).searchParams;
    const offset=Number(params.get("offset")),limit=Number(params.get("limit"));
    return route.fulfill({json:{items:catalog.slice(offset,offset+limit)}});
  });
  await page.goto("/search?trending=1");
  const cards=page.locator(".book-grid .book-title");
  const more=page.getByRole("button",{name:"Xem thêm sản phẩm"});
  await expect(cards).toHaveCount(24);
  await expect(cards.first()).toHaveText("Sách 0");
  // Nhập bổ sung làm sản phẩm ở trang sau nhảy lên đầu.
  catalog.unshift(catalog.pop()!);
  await more.click();
  await expect(cards).toHaveText(catalog.map(item=>item.name));
  await expect(more).toHaveCount(0);
});

test("loading a third page does not skip an item after a product leaves the popular list", async ({page})=>{
  await mockApi(page);
  const catalog=Array.from({length:73},(_,i)=>({
    ...product,product_code:"PB"+i,name:"Tập "+i,url:"/products/pb"+i,best_seller:true,
  }));
  const offsets:number[]=[];
  await page.route("**/api/v1/storefront/products?*",route=>{
    const params=new URL(route.request().url()).searchParams;
    const offset=Number(params.get("offset")),limit=Number(params.get("limit"));
    offsets.push(offset);
    return route.fulfill({json:{items:catalog.slice(offset,offset+limit)}});
  });
  await page.goto("/search?best_seller=1");
  const cards=page.locator(".book-grid .book-title");
  const more=page.getByRole("button",{name:"Xem thêm sản phẩm"});
  await more.click();
  await expect(cards).toHaveCount(48);
  expect(offsets).toEqual([0,24]);
  catalog.shift();
  await more.click();
  await expect(cards).toHaveText(catalog.map(item=>item.name));
  await expect(more).toHaveCount(0);
});

test("changing categories cancels an older page of results and failed searches can be retried", async ({page}) => {
  await mockApi(page);
  let release!:()=>void;
  const slowPage=new Promise<void>(resolve=>{release=resolve;});
  let interrupted=false;
  page.on("requestfailed",req=>{if(req.url().includes("offset=24"))interrupted=true;});
  await page.route("**/api/v1/storefront/products?*",async route=>{
    const params=new URL(route.request().url()).searchParams;
    if(params.get("product_type")==="other")return route.fallback();
    if(params.get("offset")==="24"){
      await slowPage;
      return route.fulfill({json:{items:[product]}});
    }
    return route.fulfill({json:{items:Array.from({length:25},(_,n)=>({...product,product_code:"SP"+n}))}});
  });
  await page.goto("/");
  const more=page.waitForRequest(req=>req.url().includes("offset=24"));
  await page.getByRole("button",{name:"Xem thêm sản phẩm"}).click();
  await more;
  await page.getByRole("button",{name:"Bộ lọc"}).click();
  await page.getByRole("button",{name:/Sản phẩm khác/}).click();
  await page.getByRole("button",{name:"Áp dụng"}).click();
  await expect(page.getByRole("link",{name:otherProduct.name})).toBeVisible();
  release();
  await expect.poll(()=>interrupted).toBe(true);
  await expect(page.locator(".book-grid a")).toHaveCount(1);

  await page.route("**/api/v1/storefront/products?*",route=>route.fulfill({
    status:503,json:{detail:"Máy chủ đang bận."},
  }),{times:1});
  await page.getByRole("searchbox",{name:"Tìm kiếm sản phẩm"}).fill("bút");
  await page.getByRole("searchbox",{name:"Tìm kiếm sản phẩm"}).press("Enter");
  await expect(page).toHaveURL(/\/search\?.*type=other/);
  await expect(page.locator("#store-products").getByRole("alert")).toBeVisible();
  await expect(page.getByText("Chưa tìm thấy sản phẩm phù hợp")).toHaveCount(0);
  await page.getByRole("button",{name:"Thử lại"}).click();
  await expect(page.getByRole("link",{name:otherProduct.name})).toBeVisible();
});

test("cart load failures are distinct from an empty cart and can be retried", async ({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart()}));
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({
    status:503,json:{detail:"Không thể tải giỏ hàng."},
  }),{times:1});
  await page.goto("/cart");
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByText("Giỏ hàng đang trống")).toHaveCount(0);
  await page.getByRole("button",{name:"Thử lại"}).click();
  await expect(page.locator(".cart-line-title")).toHaveText(product.name);
});

test("checkout waits for the quantity entered immediately before clicking", async ({page})=>{
  await mockApi(page);
  let quantity=1;
  let release!:()=>void;
  const pending=new Promise<void>(resolve=>{release=resolve;});
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart(quantity)}));
  await page.route("**/api/v1/storefront/cart/items/*",async route=>{
    await pending;
    quantity=route.request().postDataJSON().quantity;
    await route.fulfill({json:fullCart(quantity)});
  });
  await page.goto("/cart");
  const input=page.getByRole("spinbutton",{name:"Số lượng "+product.name});
  await input.fill("4");
  await page.getByRole("link",{name:"Tiến hành thanh toán"}).click();
  await expect(page).toHaveURL(/\/cart$/);
  release();
  await expect(page).toHaveURL(/\/checkout$/);
  expect(quantity).toBe(4);
  await expect(page.locator(".checkout-layout")).toContainText("600.000");
  for(const width of [320,481,600,740,768]){
    await page.setViewportSize({width,height:825});
    const wrap=page.locator(".checkout-product-table-wrap");
    expect(await wrap.evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(1);
  }
});

test("a failed quantity update keeps the customer on the cart with the original amount", async ({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart()}));
  await page.route("**/api/v1/storefront/cart/items/*",route=>route.fulfill({
    status:409,json:{detail:"Số lượng vượt quá tồn khả dụng."},
  }));
  await page.goto("/cart");
  const input=page.getByRole("spinbutton",{name:"Số lượng "+product.name});
  await input.fill("6");
  await page.getByRole("link",{name:"Tiến hành thanh toán"}).click();
  await expect(page.locator(".cart-summary").getByRole("alert")).toContainText("vượt quá tồn");
  await expect(input).toHaveValue("1");
  await expect(page.locator(".cart-total")).toContainText("150.000");
  await expect(page).toHaveURL(/\/cart$/);
});

test("a slow account lookup cannot flash guest checkout or overwrite the recipient", async ({page})=>{
  await mockApi(page);
  let release!:()=>void;
  const pending=new Promise<void>(resolve=>{release=resolve;});
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:fullCart()}));
  await page.route("**/api/v1/storefront/auth/me",async route=>{
    await pending;
    await route.fulfill({json:{authenticated:true,customer:{
      customer_code:"KH01",full_name:"Nguyễn An",phone:"0912345678",email:"an@example.test",
    }}});
  });
  await page.goto("/checkout");
  await expect(page.getByText("Đang tải thông tin tài khoản...")).toBeVisible();
  await expect(page.locator(".checkout-guest-note")).toHaveCount(0);
  await expect(page.getByText("Giỏ hàng chưa có sản phẩm")).toHaveCount(0);
  release();
  await expect(page.getByText(/Bạn chưa có địa chỉ nhận hàng/)).toBeVisible();
  await expect(page.locator(".checkout-recipient-panel input")).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Đặt hàng"})).toBeDisabled();
  await page.getByRole("button",{name:"Thêm địa chỉ"}).click();
  await expect(page.getByLabel("Tên người nhận")).toHaveValue("Nguyễn An");
  await page.getByLabel("Tỉnh / Thành phố").selectOption("1000017");
  await page.getByLabel("Phường / Xã / Đặc khu").selectOption("1000101");
  await page.getByLabel("Số nhà, tên đường, thôn/ấp hoặc tòa nhà").fill("14 Trần Phú");
  await page.getByRole("button",{name:"Lưu địa chỉ"}).click();
  await expect(page.locator(".checkout-address.selected")).toContainText("14 Trần Phú");
  await expect(page.locator(".address-editor")).toHaveCount(0);
  await expect(page.locator(".checkout-guest-note")).toHaveCount(0);
});

test("a stock conflict refreshes the basket and waits for approval before reducing a line",async({page})=>{
  await mockApi(page);
  let stock=8,quantity=4;
  const edits:number[]=[];
  const basket=()=>{
    const cart=fullCart(quantity);
    cart.items[0].available_quantity=stock;
    return cart;
  };
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:basket()}));
  await page.route("**/api/v1/storefront/cart/items/*",route=>{
    const next=route.request().postDataJSON().quantity;
    edits.push(next);
    stock=2;
    if(next>stock)return route.fulfill({status:409,json:{detail:"Số lượng vượt quá tồn khả dụng."}});
    quantity=next;
    return route.fulfill({json:basket()});
  });
  await page.goto("/cart");
  await page.getByRole("button",{name:"Tăng số lượng "+product.name}).click();
  const reduce=page.getByRole("button",{name:"Giảm còn 2 sản phẩm"});
  await expect(reduce).toBeEnabled();
  expect(edits).toEqual([5]);
  await expect(page.locator(".cart-total")).toContainText("600.000");
  await expect(page.locator(".cart-summary a")).toHaveAttribute("aria-disabled","true");
  await reduce.click();
  await expect(page.locator(".cart-total")).toContainText("300.000");
  await expect(page.getByRole("link",{name:"Tiến hành thanh toán"})).toBeEnabled();
  await expect(page.locator(".cart-summary").getByRole("alert")).toHaveCount(0);
  expect(edits).toEqual([5,2]);
});

test("checkout applies one voucher at a time and requotes both removal and replacement",async({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:{...fullCart(),ghn_available:true}}));
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>{
    const voucher_code=route.request().postDataJSON().voucher_code;
    if(voucher_code==="DON300")return route.fulfill({status:409,json:{detail:"Voucher áp dụng cho đơn từ 300.000 đ. Mua thêm 150.000 đ tiền hàng để dùng mã."}});
    const discount=voucher_code==="SACH20"?30000:voucher_code==="TET10"?15000:0;
    return route.fulfill({json:{quote:"offer",weight:300,shipping_fee:21800,total:171800-discount,
      voucher_code,discount,max_discount:voucher_code==="SACH20"?30000:60000,line_discounts:{[product.product_code]:discount}}});
  });
  let placed: Record<string,unknown>|undefined;
  await page.route("**/api/v1/storefront/orders",route=>{
    placed=route.request().postDataJSON();
    return route.fulfill({status:400,json:{detail:"Đã kiểm tra mã"}});
  });
  await page.goto("/checkout");
  await fillRecipient(page);
  const total=page.locator(".checkout-total-final");
  const input=page.getByLabel("Mã voucher",{exact:true});
  const submit=page.getByRole("button",{name:"Đặt hàng",exact:true});
  await expect(total).toContainText(/171[.,]800/);
  await input.fill("DON300");
  await input.press("Enter");
  await expect(page.locator(".checkout-voucher")).toContainText("Mua thêm 150.000 đ");
  await expect(submit).toBeDisabled();
  await page.getByRole("button",{name:"Bỏ mã"}).click();
  await expect(total).toContainText(/171[.,]800/);
  await input.fill("sach20");
  await expect(submit).toBeDisabled();
  await page.getByRole("button",{name:"Áp dụng",exact:true}).click();
  await expect(total).toContainText(/141[.,]800/);
  await expect(page.locator(".checkout-product-table")).toContainText(/Giảm 30[.,]000/);
  await expect(page.locator(".checkout-product-table del")).toContainText(/150[.,]000/);
  await expect(page.locator(".checkout-product-table .line-discount strong")).toContainText(/120[.,]000/);
  await expect(total).toContainText(/Tiết kiệm 30[.,]000/);
  await expect(page.locator(".checkout-voucher")).toContainText("đã đạt mức tối đa");
  await page.setViewportSize({width:390,height:844});
  await page.getByRole("button",{name:"Bỏ mã"}).click();
  await expect(total).toContainText(/171[.,]800/);
  await expect(total).not.toContainText("Tiết kiệm");
  await expect(page.locator(".checkout-product-table del")).toHaveCount(0);
  await input.fill("SACH20");
  await input.press("Enter");
  await expect(total).toContainText(/141[.,]800/);
  await input.fill("TET10");
  await page.getByRole("button",{name:"Thay mã"}).click();
  await expect(total).toContainText(/156[.,]800/);
  await expect(page.locator(".checkout-voucher")).toContainText(/Tối đa 60[.,]000/);
  await submit.click();
  await expect.poll(()=>placed).toMatchObject({voucher_code:"TET10",expected_total:156800});
});

test("cart and checkout show voucher names in the picker and savings in the totals",async({page})=>{
  await mockApi(page);
  const cart=fullCart();
  const common={end_at:"2035-09-30T23:59:00",scope:"shop",eligible:true,reason:null,products:[],
    minimum_quantity:0,minimum_subtotal:0,max_discount:0,per_account_limit:0};
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:cart}));
  await page.route("**/api/v1/storefront/vouchers",route=>route.fulfill({json:{revision:cart.revision,items:[
    {...common,code:"SACH10",name:"Tháng đọc sách",saving:15000,rate:10,line_discounts:{[product.product_code]:15000}},
    {...common,scope:"shipping",code:"SHIP",name:"Miễn phí giao",saving:null,rate:100},
    {...common,code:"VIP",name:"Thành viên",rate:25,saving:0,eligible:false,reason:"Đăng nhập để dùng mã."},
  ]}}));
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>{
    const voucher_code=route.request().postDataJSON().voucher_code;
    const discount=voucher_code==="SACH10"?15000:0;
    const shipping_discount=voucher_code==="SHIP"?21800:0;
    return route.fulfill({json:{quote:"offer",weight:300,shipping_fee:21800-shipping_discount,
      total:171800-shipping_discount-discount,voucher_code,discount,shipping_discount,line_discounts:{[product.product_code]:discount}}});
  });
  let placed:Record<string,unknown>|undefined;
  await page.route("**/api/v1/storefront/orders",route=>{
    placed=route.request().postDataJSON();
    return route.fulfill({status:400,json:{detail:"Đã kiểm tra đơn"}});
  });
  await page.setViewportSize({width:390,height:844});
  await page.goto("/cart");
  const shelf=page.getByRole("region",{name:"Kho voucher"});
  const launch=shelf.getByRole("button",{name:/Chọn voucher|Đổi voucher/});
  await expect(launch).toContainText("Chưa chọn voucher");
  await expect(launch).not.toContainText(/Gợi ý|Tiết kiệm|SACH10|SHIP/);
  const picker = page.getByRole("dialog",{name:"Chọn voucher"});
  await shelf.getByRole("button",{name:/Chọn voucher/}).click();
  await expect(picker).not.toContainText(/Gợi ý|Tiết kiệm|15[.,]000/);
  const shop=picker.locator(".voucher-choice").filter({hasText:"SACH10"});
  const ship=picker.locator(".voucher-choice").filter({hasText:"SHIP"});
  await expect(shop.locator("strong")).toHaveText("Tháng đọc sách");
  await expect(ship.locator("strong")).toHaveText("Miễn phí giao");
  await expect(shop).toHaveAttribute("aria-pressed","false");
  await expect(shop.locator(".voucher-toggle")).toHaveText("Chọn");
  await expect(picker.getByRole("button",{name:"Chọn mã VIP"})).toBeDisabled();
  await expect(picker).toContainText("Đăng nhập để dùng mã.");
  await expect(picker.getByText("Thành viên")).toBeVisible();
  await picker.getByRole("button",{name:"Điều kiện VIP"}).click();
  await expect(picker.getByText(/Giảm 25% tiền hàng/)).toBeVisible();
  await picker.getByRole("button",{name:"Chọn mã SACH10"}).click();
  await expect(shop).toHaveAttribute("aria-pressed","true");
  await expect(shop.locator(".voucher-toggle")).toHaveText("Đã chọn");
  await expect(ship.locator(".voucher-toggle")).toHaveText("Chọn");
  await expect(picker.getByRole("status")).toContainText("Đã chọn 1 voucher · SACH10");
  await expect(picker.getByRole("status")).toContainText("Tháng đọc sách");
  await expect(picker.getByRole("status")).not.toContainText(/15[.,]000|135[.,]000/);
  await expect(page.locator(".cart-total")).toContainText(/150[.,]000/);
  await picker.getByRole("button",{name:"Quay lại"}).click();
  await expect(picker).toBeHidden();
  await expect(launch).toContainText("Chưa chọn voucher");
  await shelf.getByRole("button",{name:/Chọn voucher/}).click();
  await expect(picker.getByRole("status")).toContainText("Chưa chọn voucher");
  await picker.getByRole("button",{name:"Chọn mã SACH10"}).click();
  await picker.getByRole("button",{name:"Đồng ý"}).click();
  await expect(launch).toContainText("Đã chọn SACH10");
  await expect(launch).toContainText("Tháng đọc sách");
  await expect(launch).not.toContainText(/15[.,]000/);
  await expect(page.locator(".cart-line-total .line-discount")).toContainText(/Dự kiến giảm 15[.,]000/);
  await expect(page.locator(".cart-line-total strong")).toContainText(/135[.,]000/);
  await expect(page.locator(".cart-total")).toContainText(/135[.,]000/);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole("link",{name:"Tiến hành thanh toán"}).click();
  await expect(page.getByLabel("Mã voucher",{exact:true})).toHaveValue("SACH10");
  await fillRecipient(page);
  await expect(page.locator(".checkout-total-final")).toContainText(/156[.,]800/);
  await expect(page.locator(".checkout-total-final")).toContainText(/Tiết kiệm 15[.,]000/);
  await expect(launch).toContainText("Tháng đọc sách");
  await expect(launch).toContainText("Đã chọn SACH10");
  await expect(launch).not.toContainText(/Gợi ý|Tiết kiệm nhất|SHIP|21[.,]800/);
  await shelf.getByRole("button",{name:/Đổi voucher/}).click();
  await picker.getByRole("button",{name:"Chọn mã SHIP"}).click();
  await expect(shop.locator(".voucher-toggle")).toHaveText("Chọn");
  await expect(ship.locator(".voucher-toggle")).toHaveText("Đã chọn");
  await expect(picker.locator('[aria-pressed="true"]')).toHaveCount(1);
  await expect(picker.getByRole("status")).toContainText("Miễn phí giao");
  await expect(picker).not.toContainText(/21[.,]800|15[.,]000/);
  await expect(page.getByLabel("Mã voucher",{exact:true})).toHaveValue("SACH10");
  await picker.getByRole("button",{name:"Đồng ý"}).click();
  await expect(launch).toContainText("Đã chọn SHIP");
  await expect(launch).toContainText("Miễn phí giao");
  await expect(launch).not.toContainText(/SACH10|21[.,]800/);
  await expect(page.locator(".checkout-total-final")).toContainText(/150[.,]000/);
  await expect(page.locator(".checkout-total-final")).toContainText(/Tiết kiệm 21[.,]800/);
  await expect(page.locator(".checkout-product-table del")).toHaveCount(0);
  await expect(page.locator(".checkout-freight del")).toContainText(/21[.,]800/);
  await expect(page.locator(".checkout-freight strong")).toContainText(/₫\s*0\s*₫/);
  await expect(page.locator(".checkout-total-breakdown")).toContainText("Giảm phí giao · SHIP");
  await expect(page.locator(".checkout-total-breakdown")).not.toContainText("SACH10");
  await page.getByRole("button",{name:"Đặt hàng",exact:true}).click();
  await expect.poll(()=>placed).toMatchObject({voucher_code:"SHIP",expected_total:150000});
  expect(JSON.stringify(placed)).not.toContain("SACH10");
});

test("capped freight shows gross, net and savings at checkout and clears them on removal",async({page})=>{
  await mockApi(page);
  const cart=fullCart();
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:cart}));
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>{
    const voucher_code=route.request().postDataJSON().voucher_code;
    const shipping_discount=voucher_code==="SHIP30"?29700:0;
    const shipping_fee=37700-shipping_discount;
    return route.fulfill({json:{quote:"delivery",weight:300,shipping_fee,voucher_code,shipping_discount,
      total:cart.subtotal+shipping_fee,max_discount:29700}});
  });
  await page.setViewportSize({width:320,height:640});
  await page.goto("/checkout");
  await fillRecipient(page);
  const fee=page.locator(".checkout-freight");
  const total=page.locator(".checkout-total-final");
  await expect(total).toContainText(/187[.,]700/);
  await page.getByLabel("Mã voucher",{exact:true}).fill("SHIP30");
  await page.getByRole("button",{name:"Áp dụng",exact:true}).click();
  await expect(total).toContainText(/158[.,]000/);
  await expect(total).toContainText(/Tiết kiệm 29[.,]700/);
  await expect(fee.locator("del")).toContainText(/37[.,]700/);
  await expect(fee.locator("strong")).toContainText(/8[.,]000/);
  await expect(fee).toContainText(/Giảm 29[.,]700.*phí vận chuyển/);
  await expect(page.locator(".checkout-product-table del")).toHaveCount(0);
  await fee.scrollIntoViewIfNeeded();
  await expect(total).toBeInViewport();
  const submit=page.getByRole("button",{name:"Đặt hàng",exact:true});
  await submit.click({trial:true});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await page.getByRole("button",{name:"Bỏ mã",exact:true}).click();
  await expect(total).toContainText(/187[.,]700/);
  await expect(total).not.toContainText("Tiết kiệm");
  await expect(fee.locator("del")).toHaveCount(0);
});

test("voucher picker keeps terms readable and confirms removal on narrow screens",async({page})=>{
  await mockApi(page);
  const cart=fullCart();
  const name="Ưu đãi 20% dành cho bạn đọc yêu thích tiểu thuyết và truyện tranh Việt Nam";
  const common={end_at:"2035-09-30T23:59:00",scope:"shop",eligible:true,reason:null,products:[],
    minimum_quantity:0,minimum_subtotal:100000,max_discount:0,per_account_limit:0};
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:cart}));
  await page.route("**/api/v1/storefront/vouchers",route=>route.fulfill({json:{revision:cart.revision,items:[
    ...Array.from({length:5},(_,i)=>({...common,code:"DOC"+i,rate:25,saving:37500,name:"Ưu đãi đọc sách"})),
    {...common,code:"SACH20",name,scope:"items",item_count:1,saving:30000,rate:0,per_account_limit:12,account_uses_left:10},
    {...common,code:"BOSACH",name:"Trọn bộ sách",scope:"items",rate:0,saving:0,eligible:false,
      item_count:2,require_bundle:true,products:["Tập 1","Tập 2"],reason:"Giỏ còn thiếu 1 loại."},
    ...Array.from({length:5},(_,i)=>({...common,scope:"shipping",code:"SHIP"+i,rate:100,max_discount:70000,
      name:"Miễn phí giao",saving:null,eligible:false,minimum_subtotal:200000,reason:"Mua thêm 50.000 đ tiền hàng để dùng mã."})),
  ]}}));
  await page.setViewportSize({width:320,height:640});
  await page.goto("/cart");
  const picker=page.getByRole("dialog",{name:"Chọn voucher"});
  await page.getByRole("button",{name:/Chọn voucher/}).click();
  await expect(picker.getByText("×10")).toBeVisible();
  await expect(picker.getByText("Bạn đã dùng 2/12 lượt")).toBeVisible();
  await picker.getByRole("button",{name:"Điều kiện BOSACH"}).click();
  await expect(picker.getByText("Tập 1, Tập 2")).toBeVisible();
  await expect(picker).not.toContainText("Giảm 0%");
  await expect(picker).toContainText("HSD 30.09.2035");
  const choice=picker.getByRole("button",{name:"Chọn mã SACH20"});
  await expect(choice.locator("strong")).toHaveText(name);
  await expect(choice).not.toContainText(/30[.,]000/);
  await choice.click();
  await expect(picker.getByRole("status")).toContainText(name);
  await picker.getByRole("button",{name:"Điều kiện SHIP4"}).click();
  await expect(picker.getByRole("button",{name:"Đồng ý"})).toBeInViewport();
  expect(await picker.locator(".voucher-list").evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
  await picker.getByRole("button",{name:"Đồng ý"}).click();
  await expect(page.locator(".cart-total")).toContainText(/120[.,]000/);
  await expect(page.getByRole("button",{name:/Đổi voucher/})).toContainText(name);
  await page.getByRole("button",{name:/Đổi voucher/}).click();
  await expect(picker.getByRole("button",{name:"Bỏ mã SACH20"})).toBeInViewport({ratio:0.95});
  await picker.getByRole("button",{name:"Bỏ mã SACH20"}).click();
  await page.keyboard.press("Escape");
  await expect(page.locator(".cart-total")).toContainText(/120[.,]000/);
  await page.getByRole("button",{name:/Đổi voucher/}).click();
  await picker.getByRole("button",{name:"Bỏ mã",exact:true}).click();
  await expect(picker.getByRole("status")).toContainText("Chưa chọn voucher");
  await expect(picker.locator('[aria-pressed="true"]')).toHaveCount(0);
  await picker.getByRole("button",{name:"Đồng ý"}).click();
  await expect(page.getByRole("region",{name:"Kho voucher"})).toContainText("Chưa chọn voucher");
  await expect(page.locator(".cart-total")).toContainText(/150[.,]000/);
});

test("Vietnamese winner and fallback cover use the poll heading font",async({page})=>{
  await mockApi(page);
  const name="Bản Thiết Kế Vĩ Đại";
  const books=[name.normalize("NFD"),"Đất rừng phương Nam"].map((name,i)=>({
    code:"BC"+i,name,author:"Leonard Mlodinow, Stephen Hawking",url:"/products/bc"+i,
    image:"/assets/products/placeholder.svg",chosen:false,votes:1-i,
  }));
  const game={id:8,title:"Cuốn sách được yêu thích nhất",current:1,now:"2026-08-01T00:00:00Z",
    rounds:[[{slot:1,books,winner:"BC0"}]],deadline:null,finished:"2026-08-01T00:00:00Z"};
  await page.route("**/api/v1/storefront/book-vote",route=>route.fulfill({json:{game}}));
  await page.goto("/binh-chon");
  const heading=page.locator(".poll-hero h1");
  const font=await heading.evaluate(el=>getComputedStyle(el).fontFamily);
  for(const selector of [".poll-champion h2",".poll-champion .poll-fallback span"]){
    await expect(page.locator(selector)).toHaveText(name);
    await expect(page.locator(selector)).toHaveCSS("font-family",font);
  }
  await page.setViewportSize({width:375,height:812});
  const cover=page.locator(".poll-champion .poll-fallback span");
  expect(await cover.evaluate(el=>el.scrollHeight<=el.clientHeight+1)).toBeTruthy();
});

test("book vote removes a hidden winner from both the Shop board and an open history dialog",async({page})=>{
  await mockApi(page);
  const path="**/api/v1/storefront/book-vote";
  const books=["Mắt biếc","Kính vạn hoa"].map((name,i)=>({code:"S"+i,name,image:null,votes:10-i,chosen:false,url:null}));
  const game={id:8,title:"Cuộc thi tháng tám",current:1,round_count:1,started:"2026-08-01T01:00:00Z",
    rounds:[[{slot:1,books,winner:"S0"}]],deadline:null,finished:"2026-08-02T01:00:00Z",now:"2026-08-02T02:00:00Z"};
  let hidden=false;
  await page.route(path,route=>route.fulfill({json:{game:hidden ? null : game}}));
  await page.route(path+"/history",route=>route.fulfill({json:{items:hidden ? [] : [game],more:false}}));
  await page.route(path+"/history/8",route=>route.fulfill(hidden
    ? {status:404,json:{detail:"Không tìm thấy cuộc bình chọn đã kết thúc."}} : {json:{game}}));
  await page.goto("/binh-chon");
  await expect(page.locator(".poll-champion h2")).toHaveText("Mắt biếc");
  await page.getByRole("button",{name:"Lịch sử bình chọn"}).click();
  const dialog=page.getByRole("dialog");
  await dialog.getByRole("button",{name:/Cuộc thi tháng tám/}).click();
  await expect(dialog).toContainText("Quán quân · Mắt biếc");
  await expect(page.getByRole("button",{name:/Kết thúc bình chọn|Hủy bình chọn/})).toHaveCount(0);
  hidden=true;
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(page.getByText(/Mắt biếc/)).toHaveCount(0);
  await dialog.getByRole("button",{name:"Quay lại danh sách"}).click();
  await expect(dialog).toContainText("Chưa có cuộc bình chọn nào kết thúc");
  await page.keyboard.press("Escape");
  await expect(page.locator(".poll-empty")).toBeVisible();
});

test("book vote opens both branches and restores the customer's ballots on mobile", async ({page}) => {
  await page.setViewportSize({width:375,height:812});
  await mockApi(page);
  const books = ["Dế Mèn phiêu lưu ký","Đất rừng phương Nam","Tuổi thơ dữ dội","Tôi thấy hoa vàng trên cỏ xanh"]
    .map((name,i) => ({code:"BC"+i,name,author:"Tác giả "+i,url:"/products/bc"+i,image:null,chosen:false,votes:0}));
  const round = [0,2].map(i => ({slot:1+i/2,books:books.slice(i,i+2),winner:null}));
  const game = {id:7,title:"Sách tháng này",current:1,rounds:[round],now:"2026-08-01T00:00:00Z",
    deadline:"2026-08-02T00:00:00Z",finished:null};
  const votes: unknown[] = [];
  await page.route("**/api/v1/storefront/book-vote", async route => {
    const request=route.request();
    if(request.method()==="GET") return route.fulfill({json:{game}});
    expect(request.headers()["x-csrf-token"]).toBe("e2e-csrf");
    const body=request.postDataJSON();
    votes.push(body);
    const chosen=books.find(b=>b.code===body.book)!;
    chosen.chosen=true;
    chosen.votes++;
    return route.fulfill({json:{ok:true}});
  });
  await page.goto("/");
  await page.getByRole("link",{name:"Bình chọn"}).click();
  await expect(page.getByRole("heading",{name:"Nhánh B"})).toBeVisible();
  await expect(page.locator(".poll-bracket")).not.toContainText(/cặp/i);
  await page.getByRole("button",{name:"Nhánh B",exact:true}).click();
  await page.getByRole("button",{name:/Bán kết · Tuổi thơ/}).click();
  await expect(page.locator("#poll-match-2")).toBeFocused();
  await expect(page.getByRole("button",{name:/Bình chọn cho/})).toHaveCount(0);
  await page.getByRole("link",{name:/Đăng nhập để bình chọn/}).click();
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await expect(page).toHaveURL(/\/binh-chon$/);
  await page.getByRole("button",{name:/Bình chọn cho Dế Mèn/}).click();
  await expect(page.getByText("Đã chọn 1/2 cặp")).toBeVisible();
  await page.getByRole("button",{name:/Bình chọn cho Tuổi thơ/}).click();
  await expect(page.getByText("Đã chọn đủ 2/2 cặp")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Bạn đã chọn")).toHaveCount(2);
  await expect(page.getByRole("button",{name:/Bình chọn cho|Chuyển vòng/})).toHaveCount(0);
  expect(votes).toEqual([{game_id:7,round:1,slot:1,book:"BC0"},{game_id:7,round:1,slot:2,book:"BC2"}]);
  expect(await page.locator(".book-poll").evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
});

test("vote history shows local dates and past round scores without changing the live poll",async({page})=>{
  await page.setViewportSize({width:360,height:740});
  await mockApi(page);
  const books = ["Dế Mèn phiêu lưu ký","Đất rừng phương Nam","Tuổi thơ dữ dội","Tôi thấy hoa vàng trên cỏ xanh"]
    .map((name,i)=>({code:"S"+i,name,votes:i+2,chosen:false,image:null,url:null}));
  const first = [0,2].map(i=>({slot:1+i/2,books:books.slice(i,i+2),winner:books[i+1].code}));
  const final = {slot:1,books:[books[1],books[3]],winner:"S3"};
  const live={id:12,title:"Bình chọn tháng này",current:1,rounds:[[{...final,winner:null}]],
    now:"2026-09-01T00:00:00Z",round_starts:["2026-09-01T00:00:00Z"],finished:null,deadline:null};
  const old={id:11,title:"Sách hay mùa hè",started:"2026-07-31T18:00:00Z",finished:"2026-08-02T18:30:00Z",round_count:2};
  await page.route("**/api/v1/storefront/book-vote",route=>route.fulfill({json:{game:live}}));
  await page.route("**/api/v1/storefront/book-vote/history",route=>route.fulfill({json:{items:[old],more:true}}));
  await page.route("**/api/v1/storefront/book-vote/history?before=11",route=>route.fulfill({
    json:{items:[{...old,id:10,title:"Sách hay mùa xuân"}],more:false}}));
  await page.route("**/api/v1/storefront/book-vote/history/11",route=>route.fulfill({json:{game:{
    ...old,current:2,rounds:[first,[final]],round_starts:[old.started,null]}}}));
  await page.goto("/binh-chon");
  await page.getByRole("button",{name:"Lịch sử bình chọn"}).click();
  const dialog=page.getByRole("dialog",{name:"Lịch sử bình chọn"});
  await dialog.getByRole("button",{name:"Sau",exact:true}).click();
  await expect(dialog).toContainText("Sách hay mùa xuân");
  await dialog.getByRole("button",{name:"Trước",exact:true}).click();
  const title=dialog.locator(".vote-archive-entry strong");
  // Wait for the requested page before comparing styles with its description.
  await expect(title).toHaveText(old.title);
  const normal=await dialog.locator(".vote-archive-body > p:not([role])").evaluate(el=>{
    const {fontFamily,fontSize}=getComputedStyle(el);
    return {fontFamily,fontSize};
  });
  await expect(title).toHaveCSS("font-family",normal.fontFamily);
  await expect(title).toHaveCSS("font-size",normal.fontSize);
  await expect(title).toHaveCSS("font-weight","700");
  await dialog.getByRole("button",{name:/Sách hay mùa hè/}).click();
  await expect(dialog).toContainText("Quán quân · Tôi thấy hoa vàng trên cỏ xanh");
  await expect(dialog).toContainText("Chưa có dữ liệu");
  await expect(dialog).toContainText(/01:30.*03\/08\/2026/);
  await dialog.getByRole("button",{name:"Bán kết"}).click();
  await expect(dialog).toContainText(/01:00.*01\/08\/2026/);
  await expect(dialog.locator(".bv-scores article")).toHaveCount(2);
  await expect(dialog.locator(".bv-winning")).toHaveText([/Đất rừng phương Nam.*3 phiếu/,/Tôi thấy hoa vàng trên cỏ xanh.*5 phiếu/]);
  await expect(dialog.getByRole("button",{name:/Bình chọn cho/})).toHaveCount(0);
  expect(await dialog.locator(".vote-archive-body").evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
  await dialog.getByRole("button",{name:"Quay lại danh sách"}).click();
  await expect(dialog.getByRole("button",{name:/Sách hay mùa hè/})).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("heading",{name:live.title})).toBeVisible();
});

test("book bracket separates covers and traces only confirmed winners, including byes", async ({page}) => {
  await mockApi(page);
  const candidate = (i: number, votes=0) => ({
    code:"S"+i, name:"Sách "+i, image:i===2 ? "/assets/products/SP001.webp" : null,
    chosen:false, votes, url:null,
  });
  const first = [
    {slot:1, books:[candidate(1,1),candidate(2,2)], winner:"S2"},
    {slot:2, books:[candidate(3)], winner:"S3"},
    {slot:3, books:[candidate(4,3),candidate(5,2)], winner:"S4"},
    {slot:4, books:[candidate(6)], winner:"S6"},
  ];
  const second = [
    {slot:1, books:[candidate(2,3),candidate(3,1)], winner:"S2"},
    {slot:2, books:[candidate(4,0),candidate(6,2)], winner:"S6"},
  ];
  const final = {slot:1, books:[candidate(2,1),candidate(6,5)], winner:null as string|null};
  const game = {id:8,title:"Cúp mùa hè",current:3,rounds:[first,second,[final]],
    now:"2026-08-01T00:00:00Z",deadline:null,finished:null as string|null};
  await page.route("**/api/v1/storefront/book-vote", route => route.fulfill({json:{game}}));
  await page.goto("/binh-chon");
  const tree = page.locator(".poll-map");
  await expect(tree.locator(".poll-leaf")).toHaveCount(12);
  const firstPair = tree.locator(".poll-node").first();
  await expect(firstPair.locator(".poll-leaf")).toHaveCount(2);
  await expect(tree).not.toContainText(/cặp/i);
  await expect(tree.locator(".poll-column.side-A").first().locator(".poll-leaf")).toHaveCount(3);
  await expect(tree.locator(".poll-column.side-B").last().locator(".poll-leaf")).toHaveCount(3);
  expect(await tree.evaluate(el => el.scrollWidth <= el.clientWidth)).toBeTruthy();
  const [a,b,c] = await tree.locator(".poll-leaf").evaluateAll(cards =>
    cards.slice(0,3).map(card => card.getBoundingClientRect().toJSON()));
  expect(b.top).toBeGreaterThan(a.bottom);
  expect(c.top-b.bottom).toBeGreaterThan(b.top-a.bottom);
  await expect(firstPair.locator(".won")).toContainText("Sách 2");
  await expect.poll(()=>firstPair.locator(".won img").evaluate((img: HTMLImageElement)=>img.naturalWidth)).toBeGreaterThan(0);
  const lowerPath = await firstPair.locator(".poll-path path").nth(1).getAttribute("d");
  await expect(firstPair.locator(".poll-win-line")).toHaveAttribute("d",lowerPath!);
  await expect(tree.locator(".poll-win-line")).toHaveCount(6);
  await expect(tree.locator(".podium")).toContainText("Đang tranh cúp");
  await tree.getByRole("button",{name:/Tứ kết · Sách 4/}).click();
  await expect(page.locator("#poll-match-3")).toBeFocused();
  await expect(page.locator("#poll-match-3")).toContainText("Sách 4");
  final.winner="S6";
  game.finished=game.now;
  await page.reload();
  await expect(tree.locator(".poll-win-line")).toHaveCount(7);
  await expect(tree.locator(".podium")).toContainText("Sách 6");
  await expect(tree.locator(".side-B .poll-win-line")).toHaveCount(4);
  await expect(tree.locator(".side-A .poll-win-line")).toHaveCount(3);
});

test("book bracket fits, zooms and pans from a cover without opening a match", async ({page}) => {
  await page.setViewportSize({width:1360,height:900});
  await mockApi(page);
  const books = Array.from({length:16}, (_,i) => ({
    code:"S"+i,name:"Sách "+i,image:"/assets/products/SP001.webp",chosen:false,votes:0,url:null,
  }));
  const first = Array.from({length:8}, (_,i) => ({slot:i+1,books:books.slice(i*2,i*2+2),winner:null}));
  const game = {id:9,title:"Sách yêu thích",current:1,rounds:[first],
    now:"2026-08-01T00:00:00Z",deadline:null,finished:null};
  await page.route("**/api/v1/storefront/book-vote", route => route.fulfill({json:{game}}));
  await page.goto("/binh-chon");
  const map = page.getByRole("region",{name:"Đường vào chung kết"});
  const fits = () => map.evaluate(el => el.scrollWidth <= el.clientWidth && el.scrollHeight <= el.clientHeight);
  const zoom = page.getByRole("button",{name:"Kích thước gốc"});
  await map.evaluate(el => el.scrollIntoView({block:"center"}));
  await expect.poll(fits).toBe(true);
  const initial = await zoom.innerText();
  await map.hover();
  await page.mouse.wheel(0,-120);
  await expect(zoom).not.toHaveText(initial);
  await page.getByRole("button",{name:"Phóng to sơ đồ"}).click();
  await page.getByRole("button",{name:"Nhánh A",exact:true}).click();
  await expect.poll(fits).toBe(false);

  const cover = map.locator(".poll-leaf img").nth(2);
  await cover.hover();
  const box = (await cover.boundingBox())!;
  await page.mouse.down();
  await page.mouse.move(box.x+box.width/2-60, box.y+box.height/2-75, {steps:6});
  await page.mouse.up();
  await expect.poll(() => map.evaluate(el => el.scrollLeft > 50 && el.scrollTop > 65)).toBe(true);
  await expect(page.locator("#poll-match-2")).not.toBeFocused();
  await page.getByRole("button",{name:"Vừa khung"}).click();
  await expect(zoom).toHaveText(initial);
  await expect.poll(fits).toBe(true);
  await page.setViewportSize({width:375,height:812});
  await expect.poll(fits).toBe(true);
  await zoom.click();
  await expect(zoom).toHaveText("100%");
  await page.getByRole("button",{name:"Nhánh B",exact:true}).click();
  await expect.poll(() => map.evaluate(el => el.scrollLeft + el.clientWidth >= el.scrollWidth - 1)).toBe(true);
  await map.locator(".poll-leaf img").nth(10).click();
  await expect(page.locator("#poll-match-6")).toBeFocused();
});

test("product descriptions format text and lists while keeping HTML and unfinished marks literal", async ({page}) => {
  await mockApi(page);
  const description = [
    "**Sách *minh họa*** và ***quà tặng***",
    "- ++Bìa cứng++",
    "- ~~Hết quà~~",
    "1. Tập một",
    "2. Tập hai",
    "20*15*3 cm · <img src=x> · **chưa đóng",
  ].join("\n");
  await page.route("**/api/v1/storefront" + product.url, route =>
    route.fulfill({json:{item:{...detail, description}}}));
  await page.goto(product.url);
  const content = page.locator(".product-description");
  await expect(content.locator("strong em")).toHaveText(["minh họa", "quà tặng"]);
  await expect(content.locator("ul li u")).toHaveText("Bìa cứng");
  await expect(content.locator("ul li s")).toHaveText("Hết quà");
  await expect(content.locator("ol li")).toHaveText(["Tập một", "Tập hai"]);
  await expect(content).toContainText("20*15*3 cm · <img src=x> · **chưa đóng");
  await expect(content.locator("img")).toHaveCount(0);
});

test("a missing cover returns, changes in place and disappears without reloading the catalog", async ({page})=>{
  await page.clock.install();
  await mockApi(page);
  let width=0;
  let primary:string|null=null;
  let navigations=0;
  page.on("framenavigated",frame=>{if(frame===page.mainFrame())navigations++;});
  await page.route("**/api/v1/products/images/revision",route=>route.fulfill({json:{
    files:String(width),catalog:primary||"initial",
  }}));
  await page.route("**/api/v1/storefront/products?*",route=>route.fulfill({json:{
    items:[{...product,product_code:"SP502",image_url:primary}],
  }}));
  await page.route("**/api/v1/storefront/product-covers?*",route=>route.fulfill({json:{
    items:[{product_code:"SP502",image_url:primary?"/assets/products/SP001.webp":null}],
  }}));
  await page.route("**/assets/products/SP502.webp*",route=>width?route.fulfill({
    contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="40"/>',
  }):route.fulfill({status:404}));
  await page.goto("/?type=book");
  const cover=page.locator(".book-cover");
  await expect(cover.locator(".poll-fallback")).toBeVisible();
  for(const size of [20,30]){
    width=size;
    await page.clock.fastForward(10001);
    await expect(cover.locator("img")).toHaveJSProperty("naturalWidth",size);
  }
  width=0;
  await page.clock.fastForward(10001);
  await expect(cover.locator(".poll-fallback")).toBeVisible();
  primary="/assets/products/SP001.webp";
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await expect(cover.locator("img")).toHaveAttribute("src",/SP001\.webp/);
  await expect(page).toHaveURL(/type=book/);
  expect(navigations).toBe(1);
});

test("a new primary image keeps the chosen volume and quantity", async ({page})=>{
  await mockApi(page);
  let changed=false;
  const uploaded="/api/v1/products/images/"+"a".repeat(32)+".png";
  const second={...product,name:"Komi - Tập 2",url:"/products/komi-sp503",product_code:"SP503",is_book:true};
  const group={name:"Komi",items:[{...product,name:"Komi - Tập 1",is_book:true},second]};
  await page.route("**/api/v1/products/images/revision",route=>route.fulfill({json:{
    files:"same",catalog:changed?"after":"before",
  }}));
  await page.route("**/api/v1/storefront"+product.url,route=>route.fulfill({json:{item:{...detail,group}}}));
  await page.route("**/api/v1/storefront"+second.url,route=>route.fulfill({json:{item:{
    ...detail,...second,authors:[],group,images:changed?[{url:uploaded,is_primary:true,alt:"Bìa mới"}]:[],
  }}}));
  await page.route("**"+uploaded,route=>route.fulfill({
    contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="25" height="40"/>',
  }));
  await page.goto(product.url);
  await page.getByRole("button",{name:"Tập 2",exact:true}).click();
  await expect(page.locator(".product-detail-info h1")).toHaveText(second.name);
  const quantity=page.getByRole("spinbutton",{name:"Số lượng sản phẩm"});
  await quantity.fill("3");
  await quantity.blur();
  changed=true;
  await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
  await expect(page.locator(".product-main-image img")).toHaveAttribute("src",uploaded);
  await expect(quantity).toHaveValue("3");
  await expect(page.getByRole("button",{name:"Tập 2",exact:true})).toHaveAttribute("aria-pressed","true");
  await expect(page).toHaveURL(second.url);
});

test("a manual group shows one card and adds the chosen product at its own price", async ({page}) => {
  await mockApi(page);
  await page.setViewportSize({width:375,height:812});
  const cardData = {...product, product_code:"SP001", name:"YuruCamp", url:"/products/tu-sach-sp001",
    price:40000, max_price:50000, group_size:2};
  const group = {name:cardData.name, description:"Cùng nhau khám phá **những buổi cắm trại**.", items:[
    {name:"YuruCamp - Tập 1", is_book:true, image_url:null, product_code:"SP001", url:"/products/cecilia-sp001", price:40000, stock_quantity:0},
    {name:"YuruCamp - Tập 2", is_book:true, image_url:"/assets/products/second.webp", product_code:"SP010", url:"/products/hoa-co-sp010", price:50000, stock_quantity:3},
  ]};
  await page.route("**/api/v1/storefront/products?*", route => route.fulfill({json:{items:[cardData]}}));
  for (const item of group.items) {
    const respond = (route:import("@playwright/test").Route) => route.fulfill({json:{item:{...detail,...item,group}}});
    await page.route("**/api/v1/storefront"+item.url, respond);
    if (item.product_code===cardData.product_code) await page.route("**/api/v1/storefront"+cardData.url, respond);
  }
  await page.route("**/assets/products/*.webp", route=>route.fulfill({
    contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="30" height="40"><rect width="30" height="40" fill="maroon"/></svg>',
  }));
  await page.goto("/?type=book");
  const card = page.getByRole("link",{name:"YuruCamp · 2 lựa chọn"});
  await expect(card.locator("img")).toHaveAttribute("src","/assets/products/SP001.webp");
  await expect(card).toContainText("Từ 40.000");
  await card.click();
  const picker = page.getByRole("group",{name:"Phiên bản"});
  await expect(picker.getByRole("button")).toHaveCount(2);
  const first=picker.getByRole("button",{name:/^Tập 1/});
  const second=picker.getByRole("button",{name:"Tập 2",exact:true});
  await expect(first).toHaveAttribute("aria-pressed","true");
  await expect(picker.locator("img, .poll-cover, svg")).toHaveCount(0);
  await expect(first).toHaveAccessibleName("Tập 1 · Hết hàng");
  await expect(first).toHaveText("Tập 1");
  await expect(page.getByText("Tạm hết hàng")).toBeVisible();
  await expect(page.getByRole("heading",{name:"Chi tiết sản phẩm",level:2,exact:true})).toBeVisible();
  await expect(page.locator(".product-description")).toHaveText("Cùng nhau khám phá những buổi cắm trại.");
  await expect(page.locator(".product-description strong")).toHaveText("những buổi cắm trại");
  await expect(page.getByText(detail.description)).toHaveCount(0);
  await second.click();
  await expect(second).toHaveAttribute("aria-pressed","true");
  await expect(page.locator(".product-main-image img")).toHaveAttribute("src","/assets/products/second.webp");
  await expect(page).toHaveURL(new RegExp(group.items[1].url+"$"));
  await expect(page.locator(".product-detail-info h1")).toHaveText("YuruCamp - Tập 2");
  await expect(page.locator(".product-description")).toHaveText("Cùng nhau khám phá những buổi cắm trại.");
  await expect(page.locator(".product-description strong")).toHaveText("những buổi cắm trại");
  await expect(page.getByText(detail.description)).toHaveCount(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await expect(page.locator(".product-detail-price")).toContainText("50.000");
  const request = page.waitForRequest("**/api/v1/storefront/cart/items");
  await page.getByRole("button",{name:"Thêm vào giỏ hàng"}).click();
  expect((await request).postDataJSON()).toEqual({product_code:"SP010",quantity:1});
});

test("an empty group description never falls back to a member description", async ({page})=>{
  await mockApi(page);
  const group={name:"Bút gel",description:null,items:[{...otherProduct,is_book:false}]};
  await page.route("**/api/v1/storefront"+otherProduct.url,route=>route.fulfill({json:{item:{...otherDetail,group}}}));
  await page.goto(otherProduct.url);
  await expect(page.getByRole("group",{name:"Phiên bản"})).toBeVisible();
  await expect(page.locator(".product-variants button img")).toHaveCount(1);
  await expect(page.locator(".product-description")).toHaveCount(0);
  await expect(page.getByText(otherDetail.description)).toHaveCount(0);
});

test("an open book vote leads the home banners and links to a matching Vietnamese heading", async ({page}) => {
  await page.clock.install();
  await mockApi(page);
  const books = ["Sách A", "Sách B"].map((name,i) => ({name,code:"BC"+i,chosen:false,votes:0,image:null}));
  const game = {id:3,title:"Cuốn sách được yêu thích nhất",current:1,rounds:[[{slot:1,books,winner:null}]],
    deadline:null,now:"2026-08-01T00:00:00Z",finished:null as string|null};
  let open = false;
  await page.route("**/api/v1/storefront/book-vote", route => route.fulfill({json:{game:open?game:null}}));
  await page.goto("/");
  await expect(page.locator(".book-card")).toBeVisible();
  await expect(page.getByRole("heading",{name:/Tri thức mỗi ngày/})).toBeVisible();
  await expect(page.locator(".banner-controls")).toHaveCount(0);
  const typography = (selector:string) => page.locator(selector).evaluate(el => {
    const css = getComputedStyle(el);
    return [css.fontFamily,css.fontWeight];
  });
  const font = await typography(".shop-hero h1");
  open = true;
  await page.clock.fastForward(20000);
  const indicator = page.getByRole("button",{name:"Cuộc bình chọn đang mở"});
  await expect(page.locator(".banner-controls button").first()).toHaveAccessibleName("Cuộc bình chọn đang mở");
  await expect(page.locator(".home-slides > section").first()).toContainText(game.title);
  await expect(indicator).toHaveAttribute("aria-pressed","true");
  await expect(page.getByRole("heading",{name:game.title})).toBeInViewport();
  expect(await typography(".vote-slide h1")).toEqual(font);
  await page.clock.fastForward(6000);
  await expect(indicator).toHaveAttribute("aria-pressed","false");
  await expect(page.getByRole("heading",{name:/Tri thức mỗi ngày/})).toBeInViewport();
  await page.getByRole("button",{name:"Tạm dừng chuyển banner"}).click();
  await page.mouse.move(0,0);
  await page.clock.fastForward(6000);
  await expect(indicator).toHaveAttribute("aria-pressed","false");
  await indicator.click();
  await expect(indicator).toHaveAttribute("aria-pressed","true");
  await page.setViewportSize({width:360,height:800});
  const swipe = (left:boolean) => page.locator(".home-banner").evaluate((el,left) => {
    const point = (clientX:number) => new Touch({identifier:1, target:el, clientX, clientY:100});
    el.dispatchEvent(new TouchEvent("touchstart",{bubbles:true,touches:[point(left?260:40)]}));
    el.dispatchEvent(new TouchEvent("touchend",{bubbles:true,changedTouches:[point(left?40:260)]}));
  },left);
  await swipe(true);
  await expect(indicator).toHaveAttribute("aria-pressed","false");
  await swipe(false);
  await expect(indicator).toHaveAttribute("aria-pressed","true");
  await page.getByRole("link",{name:"Tham gia ngay"}).click();
  await expect(page).toHaveURL(/\/binh-chon$/);
  await expect(page.locator(".poll-hero h1")).toHaveText(game.title);
  expect(await typography(".poll-hero h1")).toEqual(font);
  await page.goto("/");
  await expect(indicator).toHaveAttribute("aria-pressed","true");
  await expect(page.getByRole("link",{name:"Tham gia ngay"})).toBeInViewport();
  game.finished = game.now;
  await page.clock.fastForward(21000);
  await expect(page.locator(".banner-controls, .vote-slide")).toHaveCount(0);
  await expect(page.getByRole("heading",{name:/Tri thức mỗi ngày/})).toBeVisible();
});

test("variant buttons remove the normalized group and preserve the original suffix on mobile", async ({page})=>{
  await mockApi(page);
  await page.setViewportSize({width:360,height:780});
  const name="Hành trình của Đào và những người bạn qua các vùng đất lạ";
  const titles=[
    "HANH TRINH CUA DAO   va nhung nguoi ban qua cac vung dat la — Tập 02",
    name.normalize("NFD")+" : Ngoại truyện",
    "Tập 3 | "+name,
    "Hành trình mới",
    name,
  ];
  const group={name,description:null,items:titles.map((title,index)=>({
    ...product,name:title,product_code:"SP"+index,is_book:true,
  }))};
  await page.route("**/api/v1/storefront"+product.url,route=>route.fulfill({json:{
    item:{...group.items[0],...detail,name:titles[0],group},
  }}));
  await page.goto(product.url);
  const picker=page.getByRole("group",{name:"Phiên bản"});
  await expect(picker.getByRole("button")).toHaveText([
    "Tập 02","Ngoại truyện","Tập 3","Hành trình mới",name,
  ]);
  await expect(page.locator(".product-detail-info h1")).toHaveText(titles[0]);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("volume options wrap into compact text-only rows on mobile", async ({page})=>{
  await mockApi(page);
  await page.setViewportSize({width:360,height:780});
  const items=Array.from({length:45},(_,i)=>({
    ...detail,product_code:"SP"+i,name:"Bộ truyện - Tập "+String(i+1).padStart(2,"0")+" (2026)",
    stock_quantity:i===5?0:3,is_book:true,
  }));
  const group={name:"Bộ truyện",description:null,items};
  await page.route("**/api/v1/storefront"+product.url,route=>route.fulfill({json:{item:{...items[0],group}}}));
  await page.goto(product.url);
  const picker=page.getByRole("group",{name:"Phiên bản"});
  const buttons=picker.getByRole("button");
  await expect(buttons).toHaveCount(45);
  await expect(buttons.first()).toHaveText("Tập 01 (2026)");
  await expect(buttons.nth(5)).toHaveAccessibleName("Tập 06 (2026) · Hết hàng");
  await expect(picker.locator("img, svg, .poll-cover")).toHaveCount(0);
  const tops=await buttons.evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().top));
  expect(tops[2]).toBe(tops[0]);
  expect(tops[3]).toBeGreaterThan(tops[0]);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("volume buttons drop punctuation belonging to the series", async ({ page }) => {
  await mockApi(page);
  for (const name of ["Haikyu!!", "One Piece (bản bìa rời)", "Cecilia & Lawrence"]) {
    const item = { ...detail, name: name + " - Tập 1", is_book: true };
    const group = { name, description: null, items: [item] };
    await page.route("**/api/v1/storefront" + product.url, route => route.fulfill({ json: { item: { ...item, group } } }));
    await page.goto(product.url);
    await expect(page.getByRole("group", { name: "Phiên bản" }).getByRole("button")).toHaveAccessibleName("Tập 1");
  }
});

test("internal shipping uses one signed flat fee for the two-level address",async({page})=>{
  const state=await mockApi(page);
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:{
    ...fullCart(),ghn_available:true,internal_shipping_fee:24000,
  }}));
  await page.route("**/api/v1/storefront/shipping/ghn/quote",route=>route.fulfill({json:{
    quote:"local-offer",shipping_method:"INTERNAL",weight:450,shipping_fee:24000,total:174000,
  }}));
  await page.goto("/checkout");
  await expect(page.getByRole("heading",{name:"Giao hàng nội bộ"})).toBeVisible();
  await expect(page.getByText(/gửi địa chỉ giao hàng cho GHN/)).toHaveCount(0);
  await fillRecipient(page);
  await expect(page.locator(".checkout-total-final")).toContainText(/174[.,]000/);
  await page.getByRole("button",{name:"Đặt hàng"}).click();
  await expect(page.locator(".shop-inline-error")).toContainText("Temporary checkout failure");
  expect(state.getCheckout()).toMatchObject({shipping_method:"INTERNAL",expected_total:174000,
    ghn_quote:"local-offer",province_id:1000017,ward_id:1000101});
});

test("owner reports a self-shipped parcel only for an approved return without pickup", async ({page}) => {
  await mockApi(page);
  await page.setViewportSize({width: 390, height: 844});
  const path = "/storefront/orders/DH000001";
  const stamp = "2026-12-15T11:00:00Z";
  const request = { id: 42, reason: "Rách bìa", status: "CHO_NHAN_HANG", created_at: stamp, reviewed_at: stamp, items: order.items };
  let handoff: unknown;
  let pickup: unknown;
  await page.route("**" + path, route => route.fulfill({json: {
    ...order, status: "DA_HOAN_TAT", tracking: {...order.tracking, status: "GIAO_THANH_CONG", delivered_at: stamp},
    returns: { window_days: 7, deadline: stamp, blocked: "Đã hết hạn tiếp nhận yêu cầu trả hàng.",
      remaining: { SP000001: 0 }, requests: [{...request, handoff, pickup, fee_payer: "buyer"}] },
  }}));
  await page.route("**" + path + "/returns/42/self-shipment", route => {
    const body = route.request().postDataJSON();
    expect(body).toEqual({carrier: "Bưu điện", tracking_code: "VN-123"});
    handoff = {...body, reported_at: stamp, received_at: null};
    return route.fulfill({json: {id: 42}});
  });
  await page.goto("/orders/DH000001");
  const panel = page.locator(".return-history");
  const report = panel.getByRole("button", {name: "Tôi đã tự gửi hàng"});
  await report.click();
  await panel.getByLabel("Đơn vị vận chuyển").fill("Bưu điện");
  await panel.getByLabel("Mã vận đơn gửi trả").fill(" ");
  await expect(panel.getByText("Xác nhận đã gửi")).toBeDisabled();
  await panel.getByLabel("Mã vận đơn gửi trả").fill("VN-123");
  await panel.getByText("Xác nhận đã gửi").click();
  await expect(panel).toContainText("Bưu điện · VN-123");
  await expect(report).toHaveCount(0);
  handoff = null;
  pickup = {tracking_code: "RET-123", ghn_status: "picking", synced_at: stamp, description: "GHN đang đến lấy hàng", shipping_fee: 25000};
  await page.reload();
  await expect(panel).toContainText("RET-123");
  await expect(panel).toContainText("GHN đang đến lấy hàng");
  await expect(panel).toContainText("Người mua trả 25.000 ₫");
  await expect(panel.getByRole("button", {name: "Chuyển trạng thái"})).toHaveCount(0);
  await expect(report).toHaveCount(0);
  expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  Object.assign(request, {internal_shipping: true});
  pickup = {tracking_code: "NB-TRA-DH000001-42", ghn_status: "ready_to_pick", description: "Chờ lấy hàng tại địa chỉ của khách"};
  await page.reload();
  await expect(panel).toContainText("Vận đơn ngược nội bộ");
  await expect(panel).not.toContainText("GHN");
  await expect(report).toHaveCount(0);
  pickup = null;
  await page.reload();
  await report.click();
  await expect(panel.getByLabel("Mã vận đơn gửi trả")).toHaveValue("NB-GUI-42");
});

test("a refunded order shows one return status, the original shipment and the refund amount", async ({page}) => {
  const state = await mockApi(page);
  await page.setViewportSize({width: 360, height: 800});
  const stamp = "2026-12-15T10:00:00Z";
  const refunded = {
    ...order, status: "DA_HOAN_TIEN", payment_status: "DA_HOAN_TIEN",
    tracking: {...order.tracking, status: "GIAO_THANH_CONG", delivered_at: stamp},
    status_history: [...order.status_history,
      {status: "CHO_DUYET_TRA", created_at: stamp},
      {status: "CHO_HOAN_TIEN", created_at: "2026-12-16T10:00:00Z"},
      {status: "DA_HOAN_TIEN", created_at: "2026-12-16T11:00:00Z"}],
    returns: {
      window_days: 7, deadline: stamp, remaining: {SP000001: 0},
      requests: [{id: 42, status: "CHO_NHAN_HANG", reason: "Bìa rách", created_at: stamp, reviewed_at: stamp,
        handoff: {carrier: "Bưu điện", tracking_code: "VN-123", reported_at: stamp, received_at: stamp},
        items: order.items}],
      inspection: {at: "2026-12-16T10:00:00Z"},
      refund: {at: "2026-12-16T11:00:00Z", amount: 180000, method: "CHUYEN_KHOAN"},
    },
  };
  state.setOrderList([{...refunded, shipment_status: "GIAO_THANH_CONG", line_count: 1}, {...order, order_code: "DH000002"}]);
  await page.route("**/storefront/orders/DH000001", route => route.fulfill({json: refunded}));
  await page.goto("/account");
  await page.getByLabel("Email").fill("an@example.test");
  await page.getByLabel("Mật khẩu").fill("BookHub_Test_123!");
  await page.locator(".auth-card form.shop-form .shop-button").click();
  await page.locator(".account-shortcuts a").nth(1).click();
  await page.getByLabel("Lọc trạng thái đơn hàng").selectOption("DA_HOAN_TIEN");
  await expect(page.locator(".purchase-card")).toHaveCount(1);
  await expect(page.locator(".purchase-state")).toHaveText("Đã hoàn tiền");
  await page.getByText("Xem chi tiết", {exact: true}).click();
  await expect(page.locator(".order-detail-heading .status-pill")).toHaveText("Đã hoàn tiền");
  await expect(page.locator(".delivery-timeline")).toContainText("Chờ duyệt trả hàng");
  await expect(page.locator(".delivery-carrier-details")).toContainText("LV-000001");
  await expect(page.locator(".return-history")).toContainText("VN-123");
  await expect(page.locator(".return-history")).toContainText("Đã hoàn 180.000 ₫ · Chuyển khoản");
  await expect(page.getByRole("button", {name: /Tôi đã tự gửi hàng|Hoàn tất đơn/})).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("Flash Sale prices, detailed filters and membership on mobile",async({page})=>{
  await mockApi(page);
  const sale={makm:"KHO20",flash_rate:20,original_price:150000,price:120000,flash_end:"2030-12-31T23:59:00"};
  await page.route("**/api/v1/storefront/products?*",route=>route.fulfill({json:{items:[{...product,...sale}]}}));
  await page.route("**/api/v1/storefront/products/*",route=>route.fulfill({json:{item:{...detail,...sale}}}));
  await page.route("**/api/v1/storefront/auth/me",route=>route.fulfill({json:{authenticated:true,
    customer:{customer_code:"KH01",full_name:"Nguyễn An",email:"an@example.com",phone:null,
      membership:{tier:2,year:2026,next_orders:15,next_spend:3000000,spend:1200000,orders:5}}}}));
  await page.setViewportSize({width:375,height:812});
  await page.goto("/");
  await page.getByRole("button",{name:"Bộ lọc"}).click();
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  await panel.getByRole("button",{name:"Tùy chỉnh"}).click();
  await panel.getByLabel("Giá đến").fill("125000");
  await panel.getByRole("button",{name:"Flash Sale"}).click();
  await panel.getByRole("button",{name:"Còn hàng"}).click();
  await panel.locator("summary").click();
  await panel.getByLabel("Tác giả",{exact:true}).fill("An");
  const query=page.waitForRequest(req=>req.url().includes("flash_only=1"));
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  expect(Object.fromEntries(new URL((await query).url()).searchParams)).toMatchObject({
    author:"An",max_price:"125000",in_stock:"1",flash_only:"1",
  });
  const card=page.getByRole("link",{name:product.name});
  await expect(card).toContainText("Flash Sale −20%");
  await expect(card.locator("del")).toContainText("150.000");
  await card.click();
  await expect(page.locator(".product-detail-price")).toContainText("120.000");
  await expect(page.locator(".product-detail-info")).toContainText("KHO20");
  await page.route("**/api/v1/storefront/membership/offers",route=>route.fulfill({json:{items:[
    {code:"BAC20",name:"Ưu đãi tháng 12",end_at:"2026-12-31T22:00:00",scope:"shop",minimum_subtotal:150000},
  ]}}));
  await page.goto("/account");
  await expect(page.locator(".shop-member")).toContainText("Hội viên Bạc");
  await expect(page.locator(".shop-member")).toContainText("Còn 10 đơn và 1.800.000 đ");
  await expect(page.locator("#member-orders")).toHaveAttribute("max","15");
  await expect(page.locator("#member-spend")).toHaveAttribute("value","1200000");
  await expect(page.getByRole("button",{name:"Sao chép mã BAC20"})).toBeVisible();
  await page.getByText("Cách tính hạng").click();
  await expect(page.locator(".shop-member")).toContainText("Kim cương · 75 đơn và 15 triệu đồng");
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
});

test("Diamond is the highest annual tier and links to its own offers on a narrow phone", async ({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/auth/me",route=>route.fulfill({json:{authenticated:true,
    customer:{customer_code:"KH04",full_name:"Nguyễn Minh Anh",email:"anh@example.com",phone:null,
      membership:{tier:4,year:2026,next_orders:null,next_spend:null,spend:15000000,orders:75}}}}));
  await page.route("**/api/v1/storefront/membership/offers",route=>route.fulfill({json:{items:[]}}));
  await page.setViewportSize({width:320,height:700});
  await page.goto("/account");
  const card=page.locator(".shop-member");
  await expect(card.locator("h2")).toHaveText("Hội viên Kim cương");
  await expect(card).toContainText("Bạn đang ở hạng cao nhất");
  await expect(card).not.toContainText("Còn ");
  await expect(card.locator("#member-spend")).toHaveJSProperty("position",1);
  await expect(card.locator("#member-orders")).toHaveJSProperty("position",1);
  await card.getByRole("link",{name:"Ưu đãi của tôi"}).click();
  await expect(page.getByRole("heading",{name:"Ưu đãi hạng Kim cương"})).toBeInViewport();
  await expect(page.getByText("Hiện chưa có voucher riêng cho hạng của bạn.")).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
});

test("home highlights live Flash Sale separately from direct product discounts",async({page})=>{
  await mockApi(page);
  const sale={...product,price:120000,original_price:150000,makm:"SALE20",flash_rate:20,flash_sold:8,
    flash_end:"2099-12-31T23:59:00",offer_scope:"flash",stock_quantity:5};
  const directOffer={...sale,...otherProduct,price:120000,offer_scope:"direct",makm:"KHO",stock_quantity:1};
  await page.route("**/api/v1/storefront/flash-sale",route=>route.fulfill({json:{items:[
    sale,directOffer,{...sale,name:"Đã hết hạn",flash_end:"2020-01-01T00:00:00"},
    {...sale,name:"Hết hàng",stock_quantity:0}
  ]}}));
  await page.route("**/api/v1/storefront/products?*",route=>route.fulfill({json:{items:[directOffer]}}));
  await page.goto("/");
  const rail=page.getByRole("region",{name:"Flash Sale hôm nay"});
  await expect(rail.getByRole("link",{name:product.name+" · Flash Sale"})).toBeVisible();
  await expect(rail.locator(".flash-rail a")).toHaveCount(1);
  await expect(rail).toContainText("120.000");
  await expect(rail).toContainText("−20%");
  const card=page.getByRole("link",{name:otherProduct.name});
  await expect(page.locator(".home-banner + .flash-shelf")).toBeVisible();
  await expect(rail.locator(".flash-progress")).toHaveText("Đã bán 8");
  await expect(card.locator(".direct-saving")).toContainText("Tiết kiệm");
  await expect(card.locator(".direct-saving")).toContainText("30.000");
  await expect(card.locator("del")).toContainText("150.000");
  await expect(card.locator(".book-price")).toContainText("120.000");
  await expect(card.locator(".direct-original span")).toHaveText("−20%");
  await expect(card.locator(".book-price")).toHaveCSS("color","rgb(181, 31, 43)");
  await expect(card.locator(".direct-saving")).toHaveCSS("background-image",/rgb\(143, 23, 34\)/);
  await page.setViewportSize({width:320,height:740});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await rail.getByRole("link",{name:"Xem tất cả"}).click();
  await expect(page).toHaveURL(/flash_only=1&in_stock=1/);
  await expect(rail).toHaveCount(0);
});

test("Flash Sale carousel counts down to the nearest end and removes expired offers",async({page})=>{
  await mockApi(page);
  await page.setViewportSize({width:390,height:844});
  await page.clock.install({time:new Date("2026-06-01T02:59:00Z")});
  await page.clock.pauseAt(new Date("2026-06-01T03:00:00Z"));
  const items=Array.from({length:5},(_,i)=>({...product,product_code:"FS"+i,name:"Sách "+i,
    offer_scope:"flash",makm:"SALE"+i,flash_rate:20,price:120000,original_price:150000,
    flash_end:i===0?"2026-06-01T10:00:02+07:00":"2026-06-01T11:00:03"}));
  await page.route("**/api/v1/storefront/flash-sale",route=>route.fulfill({json:{items}}));
  await page.goto("/");
  const rail=page.getByRole("region",{name:"Flash Sale hôm nay"});
  await expect(rail.getByRole("timer").locator("span")).toHaveText(["00","00","02"]);
  await expect(rail.locator(".flash-progress").first()).toHaveText("Đã bán 0");
  await page.clock.runFor(2000);
  await expect(rail.locator(".flash-rail a")).toHaveCount(4);
  await expect(rail.getByRole("timer").locator("span")).toHaveText(["01","00","01"]);
  await page.clock.resume();
  await rail.getByRole("button",{name:"Ưu đãi sau"}).click();
  await expect(rail.getByRole("link",{name:/Sách 4/})).toBeInViewport();
  await rail.getByRole("button",{name:"Ưu đãi trước"}).click();
  await expect(rail.getByRole("link",{name:/Sách 1/})).toBeInViewport();
});

test("direct discount percentages appear on variants, details, cart and checkout",async({page})=>{
  await mockApi(page);
  const direct={offer_scope:"direct",makm:"DOCSACH",flash_rate:20,original_price:150000};
  const group={name:product.name,description:null,items:[
    {...product,...direct,is_book:true,name:product.name+" - Tập 1",price:120000},
    {...product,is_book:true,name:product.name+" - Tập 2",product_code:"SP000002",url:"/products/tap-2-sp000002",
      offer_scope:"flash",makm:"FLASH",flash_rate:30,original_price:150000,price:105000},
  ]};
  await page.route("**/api/v1/storefront"+product.url,route=>route.fulfill({json:{item:{...detail,...direct,price:120000,group}}}));
  const cart=fullCart();
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:{...cart,subtotal:120000,
    items:[{...cart.items[0],...direct,unit_price:120000,line_total:120000}]}}));
  await page.goto(product.url);
  const variants=page.getByRole("group",{name:"Phiên bản"}).getByRole("button");
  await expect(variants.first()).toContainText("Tập 1");
  await expect(variants.first().locator("small")).toHaveText("−20%");
  await expect(variants.nth(1)).toContainText("−30%");
  await expect(page.locator(".product-detail-info .shop-flash-price > span")).toHaveText("Giảm 20%");
  await expect(page.locator(".product-detail-price")).toContainText("120.000");
  for(const [path,selector] of [["/cart",".cart-line"],["/checkout",".checkout-product-table"]]){
    await page.goto(path);
    const line=page.locator(selector);
    await expect(line.locator(".shop-flash-price > span")).toHaveText("Giảm 20%");
    await expect(line.locator("del")).toContainText("150.000");
    await expect(line).toContainText("120.000");
    await expect(page.locator("body")).not.toContainText("Giảm trực tiếp");
  }
  await expect(page.locator(".checkout-total-breakdown")).toContainText("Giảm 20% trên sản phẩm");
});

test("checkout keeps different rates separate and older orders use the stored unit price before vouchers",async({page})=>{
  await mockApi(page);
  const cart=fullCart();
  const book={...cart.items[0],makm:"DOCSACH",offer_scope:"direct",flash_rate:"25.00",
    original_price:245000,unit_price:183750,line_total:183750};
  const pen={...cart.items[0],product_code:"SP000002",name:"Bút",makm:"BUT",offer_scope:"direct",flash_rate:12.5,
    original_price:10000,unit_price:8750,line_total:8750};
  await page.route("**/api/v1/storefront/cart",route=>route.fulfill({json:{...cart,items:[book,pen],item_count:2,subtotal:192500}}));
  await page.setViewportSize({width:360,height:810});
  await page.goto("/checkout");
  await expect(page.locator(".checkout-product-table .product-discount > span")).toHaveText(["Giảm 25%","Giảm 12,5%"]);
  const summary=page.locator(".checkout-total-breakdown .voucher-saving");
  await expect(summary).toContainText("62.500");
  await expect(summary).not.toContainText("%");
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  const item={...order,items:[{...order.items[0],makm:"CŨ",original_price:245000,unit_price:183750,discount:10000,line_total:173750}]};
  await page.route("**/storefront/orders/lookup",route=>route.fulfill({json:{item}}));
  await page.goto("/orders/lookup");
  await page.getByLabel("Mã đơn hàng").fill(order.order_code);
  await page.getByLabel("Số điện thoại nhận hàng").fill(order.receiver.phone);
  await page.getByRole("button",{name:"Tra cứu đơn hàng"}).click();
  await expect(page.locator(".order-item .product-discount > span")).toHaveText("Giảm 25%");
});

test("catalog uses exact category, publisher and brand codes across search, sorting and reset",async({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/genres",route=>route.fulfill({json:{
    items:[{code:"TL01",name:"Truyện"}],categories:[{code:"DM1",name:"Thiếu nhi"}],
    publishers:[{code:"N1",name:"Văn học"},{code:"N2",name:"Văn học trẻ"}],
    brands:[{code:"H1",name:"Thiên Long"}],
  }}));
  await page.setViewportSize({width:360,height:800});
  await page.goto("/?flash_only=1");
  const toggle=page.getByRole("button",{name:"Bộ lọc"});
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  const apply=panel.getByRole("button",{name:"Áp dụng"});
  const pending=()=>page.waitForRequest(req=>new URL(req.url()).pathname==="/api/v1/storefront/products");
  await toggle.click();
  const categories=panel.getByRole("group",{name:"Danh mục",exact:true});
  const kids=categories.getByRole("button",{name:"Thiếu nhi"});
  await kids.click();
  await panel.getByRole("group",{name:"Nhà xuất bản"}).getByRole("button",{name:"Văn học",exact:true}).click();
  await panel.getByRole("button",{name:"Truyện"}).click();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  let request=pending();
  await apply.click();
  const book={category:"DM1",publisher_code:"N1",genre:"TL01",flash_only:"1"};
  expect(Object.fromEntries(new URL((await request).url()).searchParams)).toMatchObject(book);
  request=pending();
  await page.getByLabel("Sắp xếp").selectOption("price_asc");
  expect(Object.fromEntries(new URL((await request).url()).searchParams)).toMatchObject({...book,sort:"price_asc"});
  await page.getByRole("searchbox").fill("Mèo");
  await page.getByRole("searchbox").press("Enter");
  await expect(page).toHaveURL(/search\?/);
  expect(Object.fromEntries(new URL(page.url()).searchParams)).toMatchObject({...book,q:"Mèo"});
  await toggle.click();
  await expect(kids).toHaveAttribute("aria-pressed","true");
  await panel.getByRole("button",{name:"Sản phẩm khác"}).click();
  await expect(categories).toHaveCount(0);
  await panel.getByRole("group",{name:"Thương hiệu",exact:true}).getByRole("button",{name:"Thiên Long"}).click();
  request=pending();
  await apply.click();
  const other=new URL((await request).url()).searchParams;
  expect(Object.fromEntries(other)).toMatchObject({brand_code:"H1",product_type:"other",keyword:"Mèo",flash_only:"1"});
  for(const key of ["category","publisher_code","genre"])expect(other.has(key)).toBe(false);
  await toggle.click();
  request=pending();
  await panel.getByRole("button",{name:"Xóa bộ lọc"}).click();
  expect(Object.fromEntries(new URL((await request).url()).searchParams)).toEqual({keyword:"Mèo",sort:"newest",limit:"25",offset:"0"});
});

test("shop filters combine savings, origin and price, then remove only the selected constraint",async({page})=>{
  await mockApi(page);
  await page.setViewportSize({width:360,height:800});
  await page.route("**/api/v1/storefront/genres",route=>route.fulfill({json:{
    items:[],origins:[{code:"Việt Nam",name:"Việt Nam"}],
    product_types:[{code:"book",name:"Sách"},{code:"other",name:"Sản phẩm khác"}],
  }}));
  await page.goto("/search?q=sen");
  const toggle=page.getByRole("button",{name:"Bộ lọc",exact:true});
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  const request=()=>page.waitForRequest(url=>new URL(url.url()).pathname==="/api/v1/storefront/products")
    .then(r=>Object.fromEntries(new URL(r.url()).searchParams));
  await toggle.click();
  const origins=panel.getByRole("group",{name:"Xuất xứ thương hiệu"});
  await origins.getByRole("button",{name:"Việt Nam"}).click();
  await panel.getByRole("button",{name:"Từ 20%"}).click();
  await panel.getByRole("button",{name:"Dưới 50.000 đ"}).click();
  let pending=request();
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  await expect(pending).resolves.toMatchObject({min_discount:"20",origin:"Việt Nam",max_price:"49999",keyword:"sen"});
  pending=request();
  await page.getByRole("button",{name:"Bỏ lọc Giảm từ 20%"}).click();
  expect(await pending).toEqual({origin:"Việt Nam",max_price:"49999",keyword:"sen",limit:"25",offset:"0",sort:"newest"});
  await toggle.click();
  await panel.getByRole("button",{name:"Sách",exact:true}).click();
  await expect(origins).toHaveCount(0);
  await panel.locator("summary").click();
  await panel.getByLabel("Năm xuất bản").fill("2023");
  await panel.getByRole("button",{name:"Từ năm này trở đi"}).click();
  await panel.getByRole("button",{name:"Đang giảm giá"}).click();
  pending=request();
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  expect(await pending).toEqual({year_from:"2023",min_discount:"0",max_price:"49999",product_type:"book",keyword:"sen",limit:"25",offset:"0",sort:"newest"});
  pending=request();
  await page.getByLabel("Sắp xếp").selectOption("discount_desc");
  expect(await pending).toMatchObject({year_from:"2023",min_discount:"0",sort:"discount_desc"});
  pending=request();
  await page.reload();
  expect(await pending).toMatchObject({year_from:"2023",min_discount:"0",sort:"discount_desc",keyword:"sen"});
  await expect(page.getByRole("button",{name:"Bỏ lọc Từ năm 2023"})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("catalog filter groups use genre pills and reset independently",async({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/genres",route=>route.fulfill({json:{
    items:[{code:"TL1",name:"Thơ"}],categories:[{code:"DM1",name:"Văn học"}],
    publishers:[{code:"NXB1",name:"NXB Trẻ"}],brands:[{code:"H1",name:"Thiên Long"}],
    origins:[{code:"Việt Nam",name:"Việt Nam"}],
  }}));
  await page.goto("/search?q=but");
  await page.getByRole("button",{name:"Bộ lọc"}).click();
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  const button=(name:string)=>panel.getByRole("button",{name,exact:true});
  await expect(button("Tất cả thể loại")).toBeVisible();
  await expect(panel.locator("select,input[type=checkbox]")).toHaveCount(0);
  const selected=panel.getByRole("button",{pressed:true}).filter({hasNot:page.locator("svg")});
  await expect(selected).toHaveCount(8);
  const styles=await selected.evaluateAll(buttons=>buttons.map(button=>{
    const css=getComputedStyle(button);
    return [css.backgroundColor,css.color,css.borderRadius,css.fontSize,css.minHeight];
  }));
  for(const style of styles)expect(style).toEqual(styles[0]);
  await button("NXB Trẻ").click();
  await button("Văn học").click();
  await button("Tất cả danh mục").click();
  await expect(button("NXB Trẻ")).toHaveAttribute("aria-pressed","true");
  await expect(button("Văn học")).toHaveAttribute("aria-pressed","false");
  await button("Thiên Long").click();
  await expect(button("Tất cả nhà xuất bản")).toHaveAttribute("aria-pressed","true");
  await button("Việt Nam").click();
  await button("Tất cả thương hiệu").click();
  await button("Còn hàng").click();
  await button("Flash Sale").click();
  await expect(button("Còn hàng")).toHaveAttribute("aria-pressed","true");
  await expect(button("Flash Sale")).toHaveAttribute("aria-pressed","true");
  await button("Tất cả").click();
  await button("Từ 30%").click();
  await button("Tất cả ưu đãi").click();
  expect(new URL(page.url()).search).toBe("?q=but");
  const query=page.waitForRequest(req=>req.url().includes("/storefront/products?")&&req.url().includes("origin="));
  await button("Áp dụng").click();
  expect(Object.fromEntries(new URL((await query).url()).searchParams)).toEqual({
    keyword:"but",origin:"Việt Nam",sort:"newest",offset:"0",limit:"25",
  });
});

test("custom price stays editable after reopening and can be cleared with one pill on mobile",async({page})=>{
  await mockApi(page);
  await page.setViewportSize({width:320,height:700});
  await page.goto("/search?q=sach&max_price=125000");
  const toggle=page.getByRole("button",{name:"Bộ lọc"});
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  const apply=panel.getByRole("button",{name:"Áp dụng"});
  await toggle.click();
  const max=panel.getByLabel("Giá đến");
  await expect(max).toHaveValue("125.000 đ");
  await max.clear();
  await expect(max).toBeVisible();
  await max.fill("90000");
  const min = panel.getByLabel("Giá từ");
  await min.pressSequentially("11.,0000");
  await expect(min).toHaveValue("110.000 đ");
  await expect(min).toHaveCSS("text-align", "left");
  await expect(max).toHaveValue("90.000 đ");
  await expect(panel.getByRole("alert")).toContainText("Giá từ phải nhỏ hơn");
  await expect(apply).toBeDisabled();
  await expect(apply).toBeInViewport({ratio:1});
  await max.fill("160000");
  await apply.click();
  await expect(page).toHaveURL(url=>url.searchParams.get("min_price")==="110000"&&url.searchParams.get("max_price")==="160000");
  await toggle.click();
  await expect(panel.getByRole("button",{name:"Tùy chỉnh"})).toHaveAttribute("aria-pressed","true");
  await expect(max).toHaveValue("160.000 đ");
  await panel.getByRole("button",{name:"Mọi mức giá"}).click();
  await expect(max).toBeHidden();
  await apply.click();
  await expect(page).toHaveURL(url=>!url.searchParams.has("max_price")&&!url.searchParams.has("min_price"));
});

test("product highlights appear on cards and details, and quick filters survive reload",async({page})=>{
  await mockApi(page);
  const tags={trending:true,best_seller:true};
  await page.route("**/api/v1/storefront/products?*",route=>route.fulfill({json:{items:[{...product,...tags},otherProduct]}}));
  await page.route("**/api/v1/storefront"+product.url,route=>route.fulfill({json:{item:{...detail,...tags}}}));
  await page.goto("/search?q=sach");
  await expect(page.getByLabel("Sắp xếp").locator("option:checked")).toHaveText("Nổi bật");
  const card=page.getByRole("link",{name:product.name,exact:true});
  await expect(card.locator(".product-highlights span")).toHaveText(["Xu hướng","Phổ biến"]);
  await expect(page.getByRole("link",{name:otherProduct.name}).locator(".product-highlights")).toHaveCount(0);
  await expect(page.locator(".book-title").first()).toHaveCSS("font-size","17.5px");
  const toggle=page.getByRole("button",{name:"Bộ lọc"});
  await toggle.click();
  const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
  for(const label of ["Xu hướng","Phổ biến","Flash Sale"])await panel.getByRole("button",{name:label,exact:true}).click();
  const pending=page.waitForRequest(req=>req.url().includes("/storefront/products?")&&req.url().includes("best_seller=1"));
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  expect(Object.fromEntries(new URL((await pending).url()).searchParams)).toMatchObject({
    keyword:"sach",trending:"1",best_seller:"1",flash_only:"1",
  });
  await page.reload();
  await page.getByRole("button",{name:"Bỏ lọc Xu hướng"}).click();
  await expect(page).toHaveURL(url=>!url.searchParams.has("trending")&&url.searchParams.get("best_seller")==="1");
  await toggle.click();
  await panel.getByRole("button",{name:"Tất cả",exact:true}).click();
  await panel.getByRole("button",{name:"Áp dụng"}).click();
  await expect(page).toHaveURL(url=>url.search==="?q=sach");
  await card.click();
  await expect(page.locator(".product-detail-info .product-highlights span")).toHaveText(["Xu hướng","Phổ biến"]);
});

test("filter actions stay clear of support chat when the list scrolls",async({page})=>{
  await mockApi(page);
  await page.route("**/api/v1/storefront/genres",route=>route.fulfill({json:{
    items:Array.from({length:80},(_,i)=>({code:"TL"+i,name:"Thể loại "+i})),
  }}));
  for (const width of [320,390,768,840,1024]){
    await page.setViewportSize({width,height:740});
    await page.goto("/search?q=sach");
    expect(await page.locator(".shop-nav").evaluate(nav=>nav.scrollWidth<=nav.clientWidth)).toBe(true);
    await page.getByRole("button",{name:"Bộ lọc"}).click();
    const panel=page.getByRole("form",{name:"Lọc sản phẩm"});
    await panel.getByRole("button",{name:"Thể loại 79"}).click();
    const apply=panel.getByRole("button",{name:"Áp dụng"});
    await expect(apply).toBeInViewport({ratio:1});
    await expect(page.locator(".chat-launch")).toBeVisible();
    expect(await apply.evaluate(button=>{
      const a=button.getBoundingClientRect(), b=document.querySelector(".chat-launch")!.getBoundingClientRect();
      return a.right<=b.left||a.bottom<=b.top||a.top>=b.bottom;
    })).toBe(true);
    await apply.click();
    await expect(page).toHaveURL(url=>url.searchParams.get("genre")==="TL79");
  }
});
